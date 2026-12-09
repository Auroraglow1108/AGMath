package main

import (
	"bytes"
	"context"
	"database/sql"
	"errors"
	"io"
	"mime"
	"net/http"
	"net/url"
	"strconv"
	"strings"
	"time"

	"github.com/tianacloud/sdk-go/files"
	"github.com/tianacloud/sdk-go/function"
)

const partSize = 1024 * 1024
const maxPDFMiB = 160
const maxPDF = maxPDFMiB * partSize

// books.ready stores 0 for pending, 1 for single files, and 2 for segmented files.
const segmentedBook = 2

type book struct {
	ID      string `json:"id"`
	Title   string `json:"title"`
	Page    int    `json:"page"`
	Bytes   int64  `json:"bytes"`
	Created int64  `json:"created"`
	mode    int
}

type examSummary struct {
	ID       string `json:"id"`
	Title    string `json:"title"`
	Deadline *int64 `json:"deadline"`
	Done     bool   `json:"done"`
	Created  int64  `json:"created"`
}

type scanner interface{ Scan(...any) error }

func scanBook(row scanner) (b book, err error) {
	err = row.Scan(&b.ID, &b.Title, &b.Page, &b.Bytes, &b.Created, &b.mode)
	return b, err
}

func collect[T any](rows *sql.Rows, scan func(scanner) (T, error)) ([]T, error) {
	defer rows.Close()
	result := []T{}
	for rows.Next() {
		item, err := scan(rows)
		if err != nil {
			return nil, err
		}
		result = append(result, item)
	}
	return result, rows.Err()
}

func (a app) workspace(w http.ResponseWriter, r *http.Request, owner string) error {
	ctx := r.Context()
	rows, err := a.db.QueryContext(ctx, `SELECT id,title,page,bytes,created,ready FROM books WHERE owner=? AND ready>0 ORDER BY created DESC`, owner)
	if err != nil {
		return err
	}
	books, err := collect(rows, scanBook)
	if err != nil {
		return err
	}
	rows, err = a.db.QueryContext(ctx, `SELECT id,title,deadline,outcome IS NOT NULL,created FROM exams WHERE owner=? ORDER BY created DESC LIMIT 60`, owner)
	if err != nil {
		return err
	}
	exams, err := collect(rows, func(r scanner) (e examSummary, err error) {
		err = r.Scan(&e.ID, &e.Title, &e.Deadline, &e.Done, &e.Created)
		return e, err
	})
	if err != nil {
		return err
	}
	respond(w, 200, map[string]any{"books": books, "exams": exams})
	return nil
}

func bookFile(id string) string { return "agmath-pilot-private/books/" + id + ".pdf" }

func (a app) findBook(ctx context.Context, owner, id string) (book, error) {
	return scanBook(a.db.QueryRowContext(ctx, `SELECT id,title,page,bytes,created,ready FROM books WHERE owner=? AND id=? AND ready>0`, owner, id))
}

func (a app) uploadBook(w http.ResponseWriter, r *http.Request, owner string) error {
	media, _, _ := mime.ParseMediaType(r.Header.Get("Content-Type"))
	if media != "application/pdf" {
		return problem{415, "请选择 PDF 文件。"}
	}
	name, err := url.PathUnescape(r.Header.Get("x-agmath-filename"))
	if err != nil {
		return problem{400, "无法读取教材文件名。"}
	}
	if strings.HasSuffix(strings.ToLower(name), ".pdf") {
		name = name[:len(name)-4]
	}
	name, err = required(name, 140, "教材名称")
	if err != nil {
		return err
	}
	data, err := io.ReadAll(http.MaxBytesReader(w, r.Body, partSize))
	if err != nil {
		return problem{413, "这个 PDF 需要分段上传，请刷新页面后重试。"}
	}
	if !bytes.HasPrefix(data, []byte("%PDF-")) {
		return problem{400, "无法识别这个 PDF 文件。"}
	}
	b := book{ID: id(), Title: name, Page: 1, Bytes: int64(len(data)), Created: time.Now().UnixMilli()}
	ctx := r.Context()
	if err := a.reserveBook(ctx, owner, b); err != nil {
		return err
	}
	file := bookFile(b.ID)
	fileCtx := function.ContextFromRequest(r)
	_, err = a.files.Put(fileCtx, file, bytes.NewReader(data), files.PutOptions{Size: b.Bytes, ContentType: "application/pdf"})
	if err != nil {
		var storageError *files.Error
		verified := false
		if errors.As(err, &storageError) && storageError.Outcome == "unknown" && storageError.WriteID != "" {
			metadata, checkErr := a.files.Metadata(fileCtx, file)
			verified = checkErr == nil && metadata.WriteID == storageError.WriteID && metadata.Size == b.Bytes
		}
		if !verified {
			a.rollbackBook(ctx, owner, b.ID)
			return problem{502, "文件存储未确认上传，请稍后重试。"}
		}
	}
	if _, err := a.db.ExecContext(ctx, `UPDATE books SET ready=1 WHERE id=? AND owner=?`, b.ID, owner); err != nil {
		cleanup, cancel := context.WithTimeout(context.WithoutCancel(fileCtx), 10*time.Second)
		defer cancel()
		if _, lookupErr := a.findBook(cleanup, owner, b.ID); lookupErr == nil {
			respond(w, 201, b)
			return nil
		} else if errors.Is(lookupErr, sql.ErrNoRows) {
			_ = a.files.Delete(cleanup, file)
			a.rollbackBook(ctx, owner, b.ID)
		}
		return err
	}
	respond(w, 201, b)
	return nil
}

func (a app) rollbackBook(ctx context.Context, owner, id string) {
	cleanup, cancel := context.WithTimeout(context.WithoutCancel(ctx), 10*time.Second)
	defer cancel()
	_, _ = a.db.ExecContext(cleanup, `DELETE FROM books WHERE owner=? AND id=? AND ready=0`, owner, id)
}

func (a app) downloadBook(w http.ResponseWriter, r *http.Request, owner string) error {
	b, err := a.findBook(r.Context(), owner, r.PathValue("id"))
	if err != nil {
		return err
	}
	var options files.GetOptions
	path := bookFile(b.ID)
	if part := r.URL.Query().Get("part"); part != "" {
		index, err := strconv.Atoi(part)
		if err != nil || index < 0 || index >= numberOfParts(b.Bytes) {
			return problem{416, "请求的教材分段不存在。"}
		}
		if b.mode == segmentedBook {
			path = partFile(b.ID, index)
		} else {
			from := int64(index) * partSize
			to := min(from+partSize, b.Bytes) - 1
			options.Range = "bytes=" + strconv.FormatInt(from, 10) + "-" + strconv.FormatInt(to, 10)
		}
	} else if b.Bytes > partSize {
		return problem{413, "这个 PDF 需要分段读取，请刷新页面后重试。"}
	}
	response, err := a.files.Get(function.ContextFromRequest(r), path, options)
	if err != nil {
		return problem{502, "教材文件暂时无法读取，请稍后重试。"}
	}
	defer response.Body.Close()
	if options.Range != "" && response.StatusCode != http.StatusPartialContent {
		return problem{502, "教材分段暂时无法读取。"}
	}
	w.Header().Set("Content-Type", "application/pdf")
	w.Header().Set("Content-Disposition", mime.FormatMediaType("attachment", map[string]string{"filename": b.Title + ".pdf"}))
	w.Header().Set("Content-Security-Policy", "sandbox")
	w.WriteHeader(http.StatusOK)
	_, _ = io.Copy(w, response.Body)
	return nil
}

func (a app) movePage(w http.ResponseWriter, r *http.Request, owner string) error {
	var input struct{ Page int }
	if err := decode(w, r, &input); err != nil {
		return err
	}
	if input.Page < 1 || input.Page > 20000 {
		return problem{400, "页码必须是有效的正整数。"}
	}
	result, err := a.db.ExecContext(r.Context(), `UPDATE books SET page=? WHERE owner=? AND id=? AND ready>0`, input.Page, owner, r.PathValue("id"))
	if err != nil {
		return err
	}
	changed, err := result.RowsAffected()
	if err != nil {
		return err
	}
	if changed == 0 {
		return sql.ErrNoRows
	}
	respond(w, 200, map[string]int{"page": input.Page})
	return nil
}

func (a app) removeBook(w http.ResponseWriter, r *http.Request, owner string) error {
	ctx := r.Context()
	b, err := a.findBook(ctx, owner, r.PathValue("id"))
	if err != nil {
		return err
	}
	fileCtx := function.ContextFromRequest(r)
	if b.mode == segmentedBook {
		err = a.cleanParts(fileCtx, b)
	} else {
		err = a.files.Delete(fileCtx, bookFile(b.ID))
	}
	if err != nil {
		return problem{502, "文件未确认删除，请稍后重试。"}
	}
	tx, err := a.db.BeginTx(ctx, nil)
	if err != nil {
		return err
	}
	defer tx.Rollback()
	if _, err = tx.ExecContext(ctx, `DELETE FROM turns WHERE owner=? AND thread IN (SELECT id FROM threads WHERE owner=? AND book=?)`, owner, owner, b.ID); err != nil {
		return err
	}
	if _, err = tx.ExecContext(ctx, `DELETE FROM threads WHERE owner=? AND book=?`, owner, b.ID); err != nil {
		return err
	}
	if _, err = tx.ExecContext(ctx, `DELETE FROM book_parts WHERE book=?`, b.ID); err != nil {
		return err
	}
	if _, err = tx.ExecContext(ctx, `DELETE FROM books WHERE owner=? AND id=?`, owner, b.ID); err != nil {
		return err
	}
	if err := tx.Commit(); err != nil {
		return err
	}
	respond(w, 200, map[string]bool{"ok": true})
	return nil
}
