declare namespace Cloudflare {
  interface Env {
    DB?: D1Database;
    BUCKET?: R2Bucket;
    WORKOS_CLIENT_ID?: string;
    WORKOS_API_KEY?: string;
    AGMATH_PUBLIC_ORIGIN?: string;
    AGMATH_LEGACY_ORIGIN?: string;
  }
}
