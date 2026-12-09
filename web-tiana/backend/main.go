package main

import (
	"context"
	"crypto/rand"
	"database/sql"
	"encoding/hex"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"log"
	"mime"
	"net/http"
	"os"
	"regexp"
	"strings"
	"sync"
	"time"
	"unicode/utf8"

	tiana "github.com/tianacloud/sdk-go"
	tianasqlite "github.com/tianacloud/sdk-go-sqlite"
	"github.com/tianacloud/sdk-go/files"
	"github.com/tianacloud/sdk-go/function"
)

type problem struct {
	status  int
	message string
}

func (p problem) Error() string { return p.message }

type pdfStore interface {
	Put(context.Context, string, io.Reader, files.PutOptions) (files.PutReceipt, error)
	Get(context.Context, string, files.GetOptions) (*http.Response, error)
	Metadata(context.Context, string) (files.Metadata, error)
	Delete(context.Context, string) error
}

type app struct {
	db    *sql.DB
	files pdfStore
	webID string
	model modelCaller
}

type endpoint func(http.ResponseWriter, *http.Request, string) error

func (a app) protected(handler endpoint) http.HandlerFunc {
	return func(w http.ResponseWriter, r *http.Request) {
		w.Header().Set("Cache-Control", "private, no-store")
		w.Header().Set("X-Content-Type-Options", "nosniff")
		caller, ok := function.CallerFromRequest(r)
		if !ok || caller.WebID != a.webID {
			respond(w, http.StatusUnauthorized, map[string]string{"error": "请从 AGMath 的 Tiana 应用登录。"})
			return
		}
		if id := r.PathValue("id"); id != "" && !resourceID.MatchString(id) {
			respond(w, http.StatusNotFound, map[string]string{"error": "没有找到这项内容。"})
			return
		}
		if err := handler(w, r, caller.UserID); err != nil {
			var p problem
			switch {
			case errors.As(err, &p):
				respond(w, p.status, map[string]string{"error": p.message})
			case errors.Is(err, sql.ErrNoRows):
				respond(w, http.StatusNotFound, map[string]string{"error": "没有找到这项内容。"})
			default:
				log.Printf("AGMath backend %s failed (%T)", r.Pattern, err)
				respond(w, http.StatusInternalServerError, map[string]string{"error": "学习空间暂时无法完成请求，请稍后重试。"})
			}
		}
	}
}

func (a app) routes() http.Handler {
	mux := http.NewServeMux()
	mux.HandleFunc("GET /workspace", a.protected(a.workspace))
	mux.HandleFunc("POST /books", a.protected(a.uploadBook))
	mux.HandleFunc("POST /books/start", a.protected(a.startUpload))
	mux.HandleFunc("PUT /books/{id}/parts/{part}", a.protected(a.uploadPart))
	mux.HandleFunc("POST /books/{id}/finish", a.protected(a.finishUpload))
	mux.HandleFunc("DELETE /books/{id}/upload", a.protected(a.abortUpload))
	mux.HandleFunc("GET /books/{id}/pdf", a.protected(a.downloadBook))
	mux.HandleFunc("POST /books/{id}/position", a.protected(a.movePage))
	mux.HandleFunc("DELETE /books/{id}", a.protected(a.removeBook))
	mux.HandleFunc("GET /books/{id}/threads", a.protected(a.listThreads))
	mux.HandleFunc("POST /books/{id}/new-thread", a.protected(a.newThread))
	mux.HandleFunc("GET /threads/{id}", a.protected(a.listTurns))
	mux.HandleFunc("POST /threads/{id}/ask", a.protected(a.ask))
	mux.HandleFunc("POST /threads/{id}/clear", a.protected(a.clear))
	mux.HandleFunc("POST /exams", a.protected(a.newExam))
	mux.HandleFunc("GET /exams/{id}", a.protected(a.openExam))
	mux.HandleFunc("POST /exams/{id}/save", a.protected(a.saveExam))
	mux.HandleFunc("POST /exams/{id}/submit", a.protected(a.submitExam))
	return mux
}

var resourceID = regexp.MustCompile(`^[0-9a-f]{32}$`)

func id() string {
	var bytes [16]byte
	rand.Read(bytes[:])
	return hex.EncodeToString(bytes[:])
}

func respond(w http.ResponseWriter, status int, value any) {
	w.Header().Set("Content-Type", "application/json; charset=utf-8")
	w.WriteHeader(status)
	_ = json.NewEncoder(w).Encode(value)
}

func decode(w http.ResponseWriter, r *http.Request, target any) error {
	media, _, err := mime.ParseMediaType(r.Header.Get("Content-Type"))
	if err != nil || media != "application/json" {
		return problem{415, "需要 JSON 请求。"}
	}
	decoder := json.NewDecoder(http.MaxBytesReader(w, r.Body, 128*1024))
	if err := decoder.Decode(target); err != nil {
		return problem{400, "请求内容无效或过长。"}
	}
	if err := decoder.Decode(new(any)); err != io.EOF {
		return problem{400, "请求内容无效或过长。"}
	}
	return nil
}

func required(value string, maximum int, label string) (string, error) {
	value = strings.TrimSpace(value)
	if value == "" || utf8.RuneCountInString(value) > maximum {
		return "", problem{400, fmt.Sprintf("%s须填写，最多 %d 字。", label, maximum)}
	}
	return value, nil
}

func limit(value string, count int) string {
	runes := []rune(value)
	if len(runes) > count {
		return string(runes[:count])
	}
	return value
}

func configuredApp(ctx context.Context, webID string) (app, error) {
	config, err := function.ReadConfig()
	if err != nil {
		return app{}, err
	}
	endpoint, err := config.Get("SQLITE_ENDPOINT")
	if err != nil || endpoint == "" {
		return app{}, errors.New("SQLite endpoint unavailable")
	}
	secret, err := config.GetContext(ctx, "SQLITE_TOKEN")
	if err != nil || secret == "" {
		return app{}, errors.New("SQLite credential unavailable")
	}
	token, err := tiana.NewToken(strings.TrimSpace(secret))
	if err != nil {
		return app{}, errors.New("invalid SQLite credential")
	}
	connector, err := tianasqlite.NewConnector(tianasqlite.Config{
		Gateway: tiana.Config{Endpoint: endpoint, Token: token}, RequestTimeout: 15 * time.Second,
	})
	if err != nil {
		return app{}, errors.New("invalid SQLite configuration")
	}
	db := sql.OpenDB(connector)
	db.SetMaxOpenConns(8)
	db.SetMaxIdleConns(2)
	db.SetConnMaxIdleTime(time.Minute)
	return app{db: db, files: function.Files(), webID: webID, model: callModel}, nil
}

func main() {
	config, err := function.ReadConfig()
	if err != nil {
		log.Fatal(err)
	}
	webID, err := config.Get("WEB_ID")
	if err != nil || webID == "" {
		log.Fatal("WEB_ID unavailable")
	}
	var mu sync.Mutex
	var routes http.Handler
	load := func(ctx context.Context) (http.Handler, error) {
		mu.Lock()
		defer mu.Unlock()
		if routes == nil {
			a, err := configuredApp(ctx, webID)
			if err != nil {
				return nil, err
			}
			routes = a.routes()
		}
		return routes, nil
	}
	handler := http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		caller, ok := function.CallerFromRequest(r)
		if !ok || caller.WebID != webID {
			respond(w, 401, map[string]string{"error": "请从 AGMath 的 Tiana 应用登录。"})
			return
		}
		routes, err := load(function.ContextFromRequest(r))
		if err != nil {
			log.Printf("AGMath configuration: %s", err)
			respond(w, 503, map[string]string{"error": "学习空间暂时无法连接，请稍后重试。"})
			return
		}
		routes.ServeHTTP(w, r)
	})
	server := &http.Server{Addr: ":" + os.Getenv("PORT"), Handler: handler, ReadHeaderTimeout: 10 * time.Second, ReadTimeout: 75 * time.Second, IdleTimeout: 60 * time.Second}
	log.Print("AGMath pilot runtime listening")
	log.Fatal(server.ListenAndServe())
}
