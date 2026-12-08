#!/bin/bash
# 测试脚本：用假的 copilot 打印收到的参数
D="$(cd "$(dirname "$0")" && pwd)"
T="$D/testtmp"
mkdir -p "$T/bin"
cat > "$T/bin/copilot" <<'EOF'
#!/bin/bash
echo "[fake copilot] argc=$#"
for a in "$@"; do echo "ARG<<$a>>"; done
EOF
chmod +x "$T/bin/copilot" "$D/cpt"
export PATH="$T/bin:$PATH"
export CPT_MODEL_QUICK=cheap-model
printf 'l1\nl2  \nl3\nl4\nl5\n' > "$T/a.txt"

echo "== syntax"; bash -n "$D/cpt" && echo ok
echo "== dry-run with slice"; "$D/cpt" q -n -f "$T/a.txt:2-3" "explain"
echo "== log compression"
{
  printf '\033[31mstart\033[0m\n'
  i=0; while [ $i -lt 200 ]; do echo "downloading..."; i=$((i+1)); done
  i=0; while [ $i -lt 150 ]; do echo "step $i ok"; i=$((i+1)); done
  echo "Error: module not found"
  i=0; while [ $i -lt 100 ]; do echo "tail $i"; i=$((i+1)); done
} | CPT_LOG_TAIL=5 CPT_LOG_HEAD=3 "$D/cpt" ask -n "why"
echo "== real call (fake copilot)"; "$D/cpt" ask "hi there" -- --silent
