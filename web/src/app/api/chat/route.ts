import { postChat } from "@/lib/api";

const MAX_BYTES = 40_000;

/** 브라우저의 질문을 API 서버로 넘깁니다. 내용은 API 서버(api/schemas.py)가 확인합니다. */
export async function POST(request: Request) {
  const text = await request.text();
  if (text.length > MAX_BYTES) return Response.json({ detail: "질문이 너무 길어요." }, { status: 413 });
  try {
    const response = await postChat(text);
    return new Response(response.body, {
      status: response.status,
      headers: { "content-type": "application/json", "cache-control": "no-store" },
    });
  } catch (error) {
    console.error(error);
    return Response.json({ detail: "API 서버에 연결하지 못했어요." }, { status: 502 });
  }
}
