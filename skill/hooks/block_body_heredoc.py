"""PreToolUse(Bash): 리포트 본문(data/{코드}/body/)을 셸 heredoc으로 고치는 것을 막는다.
2026-12-07 피엠티 2회차: 애널리스트가 규칙을 어기고 heredoc 안 파이썬 치환으로 본문을 고쳤다(역슬래시가 깨진 전례).
본문은 Edit/Write 도구로 고친다.
2026-12-08 덕산네오룩스: body/를 grep(읽기)만 하고 heredoc은 docs/…md에 쓰는 명령까지 막았다 →
heredoc이 있을 때, 쓰기 대상이 body/인 경우만 막는다:
  ① 명령 줄의 리다이렉트·tee 대상이 body/ (cat > …/body/x.md <<EOF, tee …/body/x.md <<EOF)
  ② heredoc 내용에 body/ 경로와 쓰기(open(…,'w'/'a')·write_text·write_bytes·리다이렉트·tee·os.replace·shutil)가 함께 있음
  ③ heredoc 밖에서 cd …/body 로 들어간 뒤 heredoc 안에서 쓰기(상대 경로 — 2026-12-17 현대로템 실행 B가 이렇게 빠져나갔다)
     (ponytail: 읽기만 하는 파이썬도 다른 파일에 쓰면 막힐 수 있다 — 경로별 추적이 필요해지면 그때)."""
import json
import re
import sys

BODY = r"data[/\\]+\d{6}[/\\]+body"
REDIR = re.compile(r"(?:>>?|\btee\b(?:\s+-a)?)\s*[\"']?[^\s;|&\"']*" + BODY)
WRITE = re.compile(r"open\s*\([^\n]*?[\"'][wax]b?\+?[\"']|\.write_(?:text|bytes)\s*\(|os\.(?:replace|rename)\s*\(|shutil\.\w+\s*\(")
CD = re.compile(r"\b(?:cd|pushd)\s+([\"']?)([^;&|\n\"')]*)\1")
HEREDOC = re.compile(r"<<-?\s*([\"']?)(\w+)\1")


def split(cmd):
    """(heredoc 밖 명령 글자, [heredoc 내용…])."""
    lines, outside, docs, i = cmd.split("\n"), [], [], 0
    while i < len(lines):
        ln = lines[i]
        outside.append(ln)
        tags = [m.group(2) for m in HEREDOC.finditer(ln) if "<<<" not in ln[max(m.start() - 1, 0):m.start() + 3]]
        i += 1
        for tag in tags:  # 한 줄에 heredoc이 여럿이면 차례로
            body = []
            while i < len(lines) and lines[i].strip() != tag:
                body.append(lines[i])
                i += 1
            i += 1
            docs.append("\n".join(body))
    return "\n".join(outside), docs


def blocked(cmd):
    if "<<" not in cmd:
        return False
    outside, docs = split(cmd)
    cds = [t.strip() for _, t in CD.findall(outside)]  # 마지막 cd가 body면 heredoc은 body 안에서 돈다
    in_body = bool(cds) and bool(re.search(r"(?:^|[/\\])body[/\\]*$", cds[-1]))
    if not (in_body or re.search(BODY, cmd)):
        return False
    if not docs:
        return False
    return bool(REDIR.search(outside)) or any(REDIR.search(d) or ((in_body or re.search(BODY, d)) and WRITE.search(d)) for d in docs)


if __name__ == "__main__":
    d = json.load(sys.stdin)
    if d.get("tool_name") == "Bash" and blocked((d.get("tool_input") or {}).get("command", "")):
        print(json.dumps({"hookSpecificOutput": {
            "hookEventName": "PreToolUse", "permissionDecision": "deny",
            "permissionDecisionReason": "리포트 본문(body/)은 heredoc으로 고치지 않는다 — Edit 또는 Write 도구로 절 파일을 고쳐라."}},
            ensure_ascii=True))  # cp949 콘솔에서도 깨지지 않게 \u 이스케이프
