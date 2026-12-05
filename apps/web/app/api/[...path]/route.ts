import { NextRequest, NextResponse } from "next/server";

const STRIP_REQUEST = new Set(["connection", "host", "content-length", "transfer-encoding", "upgrade"]);
const STRIP_RESPONSE = new Set(["connection", "content-encoding", "content-length", "transfer-encoding", "upgrade"]);

async function proxy(request: NextRequest, path: string[]) {
  const backend = process.env.BACKEND_URL ?? process.env.SIGNALMAP_API_URL ?? "http://127.0.0.1:8010";
  const target = new URL(`/${path.join("/")}`, backend);
  target.search = request.nextUrl.search;
  const headers = new Headers();
  request.headers.forEach((value, key) => {
    if (!STRIP_REQUEST.has(key.toLowerCase())) headers.set(key, value);
  });

  try {
    const upstream = await fetch(target, { method: request.method, headers, cache: "no-store" });
    const responseHeaders = new Headers();
    upstream.headers.forEach((value, key) => {
      if (!STRIP_RESPONSE.has(key.toLowerCase())) responseHeaders.set(key, value);
    });
    responseHeaders.set("Cache-Control", "no-store, max-age=0");
    return new NextResponse(upstream.body, { status: upstream.status, headers: responseHeaders });
  } catch {
    return NextResponse.json({ error: "Evidence service unavailable" }, { status: 502 });
  }
}

export async function GET(request: NextRequest, context: { params: Promise<{ path: string[] }> }) {
  return proxy(request, (await context.params).path);
}

export async function POST(request: NextRequest, context: { params: Promise<{ path: string[] }> }) {
  return proxy(request, (await context.params).path);
}
