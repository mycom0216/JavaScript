import subprocess
import tempfile
from pathlib import Path
from html.parser import HTMLParser

# HTML 내부의 실행 대상 JavaScript만 찾아 파일 경로와 함께 검사한다. 외부 src나 비자바스크립트 데이터 블록은 이 단계에서 실행하지 않는다.
class Scripts(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=False)
        self.active = False
        self.parts = []
        self.scripts = []
    def handle_starttag(self, tag, attrs):
        if tag == "script":
            attrs = dict(attrs)
            self.active = not attrs.get("src") and attrs.get("type", "").lower() in ("", "text/javascript", "application/javascript", "module")
            self.module = attrs.get("type", "").lower() == "module"
            self.parts = []
    def handle_data(self, data):
        if self.active:
            self.parts.append(data)
    def handle_endtag(self, tag):
        if tag == "script" and self.active:
            self.scripts.append(("".join(self.parts), self.module))
            self.active = False

# Git 추적 파일만 대상으로 삼아 설치 파일이나 로컬 임시 파일이 CI 결과에 섞이지 않게 한다.
files = subprocess.check_output(["git", "ls-files", "-z"]).decode("utf-8").split("\0")
failures = []
count = 0
def check(path, label):
    global count
    count += 1
    result = subprocess.run(["node", "--check", str(path)], capture_output=True, text=True)
    if result.returncode:
        failures.append(label)
        print(label, result.stderr, flush=True)

with tempfile.TemporaryDirectory() as tmp:
    for name in filter(None, files):
        path = Path(name)
        if path.suffix.lower() == ".js":
            check(path, name)
        elif path.suffix.lower() in (".html", ".htm"):
            parser = Scripts()
            parser.feed(path.read_text(encoding="utf-8-sig"))
            for i, (code, module) in enumerate(parser.scripts):
                # 모듈 구문은 일반 스크립트 구문과 허용 범위가 다르므로 임시 파일 확장자를 나눠 Node에 알린다.
                target = Path(tmp) / ("script.mjs" if module else "script.js")
                target.write_text(code, encoding="utf-8")
                check(target, f"{name}: inline script {i+1}")
print(f"Checked {count} scripts; {len(failures)} failed")
if failures or not count:
    raise SystemExit(1)
