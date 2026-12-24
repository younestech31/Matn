#!/usr/bin/env bash
# تثبيت محلي (بلا جذر) لمحرّك العقود مع الواجهة الموحّدة على جهاز المستخدم.
set -euo pipefail

APP_NAME="contract-engine"
PREFIX="${PREFIX:-$HOME/.local}"
RUNTIME_DIR="${RUNTIME_DIR:-$PREFIX/lib/$APP_NAME}"
DATA_DIR="${DATA_DIR:-$HOME/.local/share/contract-engine}"
SRC_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
ROOT_DIR="$(cd "$SRC_DIR/.." && pwd)"
VENV="$RUNTIME_DIR/venv"

echo "==> مجلد البرنامج: $RUNTIME_DIR"
echo "==> مجلد بيانات المكتب: $DATA_DIR"
mkdir -p "$RUNTIME_DIR" "$DATA_DIR"

echo "==> بيئة بايثون معزولة"
python3 -m venv "$VENV"
"$VENV/bin/python" -m pip install --upgrade pip >/dev/null
"$VENV/bin/python" -m pip install -r "$SRC_DIR/requirements.txt"

echo "==> تثبيت النواة"
"$VENV/bin/python" -m pip install -e "$SRC_DIR"

echo "==> التحقق من مكتبة القوالب الرسمية (manifest_matn.json + assets/templates/matn)"
"$VENV/bin/python" "$SRC_DIR/tools/verify_library.py" --quiet || {
  echo "خطأ: مكتبة القوالب الرسمية غير مكتملة أو بصماتها لا تطابق البيان — أُوقف التثبيت" >&2
  exit 1
}

echo "==> تثبيت القوالب الرسمية في مجلد بيانات المكتب"
if ! "$VENV/bin/python" "$SRC_DIR/tools/cli.py" --data-dir "$DATA_DIR" library; then
  echo "خطأ: لم تُثبَّت القوالب الرسمية كلها — يُرفض إكمال التثبيت" >&2
  exit 1
fi

echo "==> بناء واجهة React الافتراضية وحزمة Vanilla الاحتياطية"
if [ -f "$ROOT_DIR/web/build_web.py" ] && [ -f "$ROOT_DIR/package.json" ] && [ -f "$ROOT_DIR/package-lock.json" ]; then
  if command -v npm >/dev/null 2>&1 && command -v node >/dev/null 2>&1; then
    NODE_MAJOR="$(node -p 'Number(process.versions.node.split(".")[0])')"
    if [ "$NODE_MAJOR" -lt 20 ]; then
      echo "خطأ: بناء React يتطلب Node.js 20 أو أحدث (المتوفر: $(node --version))" >&2
      exit 1
    fi
    UI_BUILD_DIR="$(mktemp -d)"
    trap 'rm -rf "$UI_BUILD_DIR"' EXIT
    cp -a "$ROOT_DIR/web" "$UI_BUILD_DIR/web"
    cp "$ROOT_DIR/package.json" "$ROOT_DIR/package-lock.json" "$ROOT_DIR/vite.config.ts" "$ROOT_DIR/tsconfig.json" "$UI_BUILD_DIR/"
    (
      cd "$UI_BUILD_DIR"
      npm ci --no-audit --no-fund
      npm run build:ui
    )
    "$VENV/bin/python" "$UI_BUILD_DIR/web/build_web.py" --with-react-shell >/dev/null
    mkdir -p "$ROOT_DIR/web/dist"
    cp -f "$UI_BUILD_DIR/web/dist/index.html" "$ROOT_DIR/web/dist/index.html"
    cp -f "$UI_BUILD_DIR/web/dist/react-shell.html" "$ROOT_DIR/web/dist/react-shell.html"
    rm -rf "$UI_BUILD_DIR"
    trap - EXIT
  elif [ -s "$ROOT_DIR/web/dist/react-shell.html" ] && [ -s "$ROOT_DIR/web/dist/index.html" ]; then
    echo "   Node.js غير متاح؛ استخدام حزمتي React وVanilla المبنيتين مسبقًا"
  elif [ -s "$SRC_DIR/desktop_runtime/web/dist/react-shell.html" ] && [ -s "$SRC_DIR/desktop_runtime/web/dist/index.html" ]; then
    echo "   Node.js غير متاح؛ استخدام حزمتي React وVanilla المضمّنتين"
  else
    echo "خطأ: يتطلب بناء React تثبيت Node.js 20+ وnpm، أو توفير حزمتي React وVanilla مبنيتين مسبقًا" >&2
    exit 1
  fi
elif [ -s "$ROOT_DIR/web/dist/react-shell.html" ] && [ -s "$ROOT_DIR/web/dist/index.html" ]; then
  echo "   استخدام حزمتي React وVanilla المبنيتين مسبقًا من مصدر الواجهة"
elif [ -s "$SRC_DIR/desktop_runtime/web/dist/react-shell.html" ] && [ -s "$SRC_DIR/desktop_runtime/web/dist/index.html" ]; then
  echo "   استخدام حزمتي React وVanilla المضمّنتين: $SRC_DIR/desktop_runtime/web/dist"
else
  echo "خطأ: حزمة React الافتراضية وحزمة Vanilla الاحتياطية غير موجودتين أو غير مكتملتين" >&2
  exit 1
fi

if [ ! -s "$ROOT_DIR/web/dist/react-shell.html" ] && [ ! -s "$SRC_DIR/desktop_runtime/web/dist/react-shell.html" ]; then
  echo "خطأ: حزمة React غير متاحة للمشغّل المكتبي — أُوقف التثبيت" >&2
  exit 1
fi

echo "==> التحقق من توفر Qt WebEngine للواجهة الموحّدة"
"$VENV/bin/python" -c "from PySide6.QtWebEngineWidgets import QWebEngineView; from PySide6.QtWebChannel import QWebChannel" >/dev/null

echo "==> أمر التشغيل (الواجهة الموحّدة web_main.py)"
mkdir -p "$PREFIX/bin"
cat > "$PREFIX/bin/$APP_NAME" <<LAUNCH
#!/usr/bin/env bash
exec "$VENV/bin/python" "$SRC_DIR/apps/desktop/web_main.py" --data-dir "$DATA_DIR" "\$@"
LAUNCH
chmod +x "$PREFIX/bin/$APP_NAME"

echo "==> قائمة التطبيقات"
mkdir -p "$PREFIX/share/applications"
sed -e "s|@EXEC@|$PREFIX/bin/$APP_NAME|g" -e "s|@ICON@|utilities-terminal|g" \
  "$SRC_DIR/installer/contract-engine.desktop" > "$PREFIX/share/applications/$APP_NAME.desktop"

cat <<DONE

تم. شغّل:  $APP_NAME
بيئة التشغيل في: $RUNTIME_DIR
بيانات المكتب في: $DATA_DIR
لإزالة البرنامج دون المساس ببيانات المكتب، احذف:
  $RUNTIME_DIR و $PREFIX/bin/$APP_NAME و $PREFIX/share/applications/$APP_NAME.desktop
(تبقى قاعدة البيانات والأرشيف والنسخ الاحتياطية محفوظة داخل $DATA_DIR)
DONE
