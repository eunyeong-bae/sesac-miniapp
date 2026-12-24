# 화면 (Next.js)

서울 나들이 타이밍의 새 화면입니다. 데이터는 `api/` 서버에서 받습니다.

```bash
npm run dev
```

API 서버를 먼저 켜야 합니다. 실행 방법은 맨 위 [CLAUDE.md](../CLAUDE.md)에 있습니다.

- `src/lib/types.ts`는 `api/schemas.py`와 같은 모양입니다. 한쪽을 고치면 함께 고칩니다.
- 글꼴은 Spoqa Han Sans Neo(SIL Open Font License)이고, 라이선스는 `src/fonts/LICENSE`에 있습니다.
- `public/art/`의 그림은 장소 사진을 연결하기 전까지 쓰는 삽화입니다.
