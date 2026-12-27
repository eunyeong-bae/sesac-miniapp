"""Vercel은 api/ 폴더만 올리므로, 배포할 때 맨 위 폴더의 공용 파일을 api/ 안으로 복사합니다."""
import shutil
from pathlib import Path

API_DIR = Path(__file__).resolve().parent
ROOT_DIR = API_DIR.parent
SHARED_FILES = (
    "core.py", "events.py", "rag.py", "chat_graph.py", "wiki_tool.py",
    "data/seoul_places.csv", "data/holidays.json", "data/guide_palace.txt", "data/guide_hangang.txt",
)


def main():
    shutil.copytree(ROOT_DIR / "wiki", API_DIR / "wiki", dirs_exist_ok=True)
    for name in SHARED_FILES:
        target = API_DIR / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT_DIR / name, target)
        print(f"복사: {name}")


if __name__ == "__main__":
    main()
