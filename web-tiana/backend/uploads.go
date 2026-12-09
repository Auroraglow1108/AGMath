package main

import (
	"bytes"
	"context"
	"errors"
	"io"
	"net/http"
	"strconv"
	"strings"
	"time"

	"github.com/tianacloud/sdk-go/files"
	"github.com/tianacloud/sdk-go/function"
)

func numberOfParts(size int64) int { return int((size + partSize - 1) / partSize) }
func partFile(id string, part int) string {
	return "agmath-pilot-private/staging/" + id + "/" + strconv.Itoa(part)
}

func (a app) reserveBook(ctx context.Context, owner string, b book) error {
	result, err := a.db.ExecContext(ctx, `INSERT INTO books(id,owner,title,bytes,created) SELECT ?,?,?,?,? WHERE (SELECT count(*) FROM books WHERE owner=? AND (ready>0 OR created>?)) < 12`, b.ID, owner, b.Title, b.Bytes, b.Created, owner, b.Created-int64(30*time.Minute/time.Millisecond))
	if err != nil {
		return err
	}
	changed, err := result.RowsAffected()
	if err != nil {
		return err
	}
	if changed == 0 {
		return problem{409, "书架最多有 12 本教材，可以先移除一本。"}
	}
	return nil
}

func (a app) startUpload(w http.ResponseWriter, r *http.Request, owner string) error {
	var input struct {
		Name  string
		Bytes int64
	}
	if err := decode(w, r, &input); err != nil {
		return err
	}
	name := strings.TrimSpace(input.Name)
	if strings.HasSuffix(strings.ToLower(name), ".pdf") {
		name = name[:len(name)-4]
	}
	name, err := required(name, 140, "教材名称")
	if err != nil {
		return err
	}
	if input.Bytes <= partSize || input.Bytes > maxPDF {
		return problem{413, "请选择不超过 " + strconv.Itoa(maxPDFMiB) + " MB 的 PDF。"}
	}
	b := book{ID: id(), Title: name, Page: 1, Bytes: input.Bytes, Created: time.Now().UnixMilli()}
	if err := a.reserveBook(r.Context(), owner, b); err != nil {
		return err
	}
	respond(w, 201, b)
	return nil
}

func (a app) uploadBookState(ctx context.Context, owner, id string) (b book, ready int, err error) {
	err = a.db.QueryRowContext(ctx, `SELECT id,title,page,bytes,created,ready FROM books WHERE owner=? AND id=? AND bytes>?`, owner, id, partSize).Scan(&b.ID, &b.Title, &b.Page, &b.Bytes, &b.Created, &ready)
	return
}

func (a app) uploadPart(w http.ResponseWriter, r *http.Request, owner string) error {
	b, ready, err := a.uploadBookState(r.Context(), owner, r.PathValue("id"))
	if err != nil {
		return err
	}
	if ready != 0 {
		return problem{409, "教材已完成上传。"}
	}
	if time.Since(time.UnixMilli(b.Created)) > 30*time.Minute {
		return problem{409, "上传已过期，请重新添加文件。"}
	}
	index, err := strconv.Atoi(r.PathValue("part"))
	if err != nil || index < 0 || index >= numberOfParts(b.Bytes) {
		return problem{400, "上传分段编号有误。"}
	}
	size := min(int64(partSize), b.Bytes-int64(index)*partSize)
	data, err := io.ReadAll(http.MaxBytesReader(w, r.Body, size))
	if err != nil || int64(len(data)) != size {
		return problem{400, "PDF 分段不完整。"}
	}
	if index == 0 && !bytes.HasPrefix(data, []byte("%PDF-")) {
		return problem{400, "无法识别这个 PDF 文件。"}
	}
	if err := a.putOnce(function.ContextFromRequest(r), partFile(b.ID, index), data, "application/octet-stream"); err != nil {
		return err
	}
	if _, err := a.db.ExecContext(r.Context(), `INSERT OR IGNORE INTO book_parts(book,position) SELECT ?,? WHERE EXISTS(SELECT 1 FROM books WHERE owner=? AND id=? AND ready=0)`, b.ID, index, owner, b.ID); err != nil {
		return err
	}
	respond(w, 200, map[string]bool{"ok": true})
	return nil
}

func (a app) putOnce(ctx context.Context, path string, data []byte, contentType string) error {
	_, err := a.files.Put(ctx, path, bytes.NewReader(data), files.PutOptions{Size: int64(len(data)), ContentType: contentType})
	if err == nil {
		return nil
	}
	var failure *files.Error
	if errors.As(err, &failure) && (failure.Outcome == "unknown" || failure.StatusCode == http.StatusConflict) {
		existing, err := a.files.Get(ctx, path, files.GetOptions{})
		if err == nil {
			defer existing.Body.Close()
			actual, readErr := io.ReadAll(io.LimitReader(existing.Body, int64(len(data))+1))
			if readErr == nil && bytes.Equal(actual, data) {
				return nil
			}
		}
	}
	return problem{502, "文件存储未确认上传，请稍后重试。"}
}

func (a app) finishUpload(w http.ResponseWriter, r *http.Request, owner string) error {
	b, ready, err := a.uploadBookState(r.Context(), owner, r.PathValue("id"))
	if err != nil {
		return err
	}
	if ready > 0 {
		respond(w, 200, b)
		return nil
	}
	result, err := a.db.ExecContext(r.Context(), `UPDATE books SET ready=? WHERE owner=? AND id=? AND ready=0 AND (SELECT count(*) FROM book_parts WHERE book=?)=?`, segmentedBook, owner, b.ID, b.ID, numberOfParts(b.Bytes))
	if err != nil {
		return err
	}
	changed, err := result.RowsAffected()
	if err != nil {
		return err
	}
	if changed == 0 {
		if _, ready, err := a.uploadBookState(r.Context(), owner, b.ID); err != nil {
			return err
		} else if ready == 0 {
			return problem{409, "PDF 分段尚未上传完整，请重新导入。"}
		}
	}
	respond(w, 200, b)
	return nil
}

func (a app) cleanParts(ctx context.Context, b book) error {
	cleanup, cancel := context.WithTimeout(context.WithoutCancel(ctx), 30*time.Second)
	defer cancel()
	const lanes = 8
	count := numberOfParts(b.Bytes)
	results := make(chan error, lanes)
	for first := 0; first < count; first += lanes {
		end := min(first+lanes, count)
		for n := first; n < end; n++ {
			go func(part int) { results <- a.files.Delete(cleanup, partFile(b.ID, part)) }(n)
		}
		var failure error
		for n := first; n < end; n++ {
			if err := <-results; err != nil {
				failure = err
			}
		}
		if failure != nil {
			return failure
		}
	}
	return nil
}

func (a app) abortUpload(w http.ResponseWriter, r *http.Request, owner string) error {
	ctx := r.Context()
	b, ready, err := a.uploadBookState(ctx, owner, r.PathValue("id"))
	if err != nil {
		return err
	}
	if ready != 0 {
		respond(w, 200, map[string]bool{"ok": true})
		return nil
	}
	result, err := a.db.ExecContext(ctx, `DELETE FROM books WHERE id=? AND owner=? AND ready=0`, b.ID, owner)
	if err != nil {
		return err
	}
	changed, err := result.RowsAffected()
	if err != nil {
		return err
	}
	if changed > 0 {
		_, _ = a.db.ExecContext(ctx, `DELETE FROM book_parts WHERE book=?`, b.ID)
		_ = a.cleanParts(function.ContextFromRequest(r), b)
	}
	respond(w, 200, map[string]bool{"ok": true})
	return nil
}
