PY ?= python3
DATA ?= /tmp/ce-dev

.PHONY: help test deps-test check-env acceptance run demo run-legacy demo-legacy cli library parity screenshots samples clean backup check dist

help:
	@echo "make deps-test   - تثبيت متطلبات الاختبار (requirements-test.txt)"
	@echo "make check-env   - فحص بيئة الاختبار (PySide6/pytest/cryptography)"
	@echo "make test        - مجموعة pytest الكاملة (تفشل إن كانت البيئة ناقصة)"
	@echo "make run         - تشغيل الواجهة الموحّدة (web_main.py + web/dist)"
	@echo "make demo        - الواجهة الموحّدة مع بيانات تجريبية"
	@echo "make run-legacy  - الواجهة القديمة (Qt widgets للمراجعة فقط)"
	@echo "make library     - تثبيت المكتبة والتحقق"
	@echo "make parity      - تقرير المطابقة الحرفية"
	@echo "make screenshots - لقطات الواجهة إلى docs/screenshots"
	@echo "make samples     - عيّنات إخراج إلى docs/samples"
	@echo "make acceptance  - اختبارات القبول + فحص مصفوفة التتبع"
	@echo "make check       - فحص تشغيلي (يفشل بلا تشفير أو بملف غير مشفّر)"
	@echo "make dist        - حزمة توزيع من الالتزام (git archive) + تحقق من الصلاحيات"
	@echo "make backup      - نسخة احتياطية (مشفّرة إن فُعّل التشفير)"

deps-test:
	$(PY) -m pip install -r requirements-test.txt

check-env:
	$(PY) tools/check_env.py --strict

test: check-env
	CE_STRICT_ENV=1 $(PY) -m pytest -q

run:
	$(PY) apps/desktop/web_main.py --data-dir $(DATA)

demo:
	MATN_DEMO_MODE=1 $(PY) apps/desktop/web_main.py --data-dir $(DATA)

run-legacy:
	MATN_ALLOW_LEGACY_QT=1 $(PY) apps/desktop/main.py --data-dir $(DATA)

demo-legacy:
	MATN_ALLOW_LEGACY_QT=1 $(PY) apps/desktop/main.py --demo --data-dir $(DATA)

library:
	$(PY) tools/cli.py --data-dir $(DATA) library

parity:
	$(PY) tools/verify_library.py

screenshots:
	PYTHONPATH=. QT_QPA_PLATFORM=offscreen $(PY) tools/screenshot_ui.py --data-dir /tmp/ce-shots

samples:
	rm -rf /tmp/ce-samples && $(PY) tools/cli.py --data-dir /tmp/ce-samples demo
	$(PY) tools/cli.py --data-dir /tmp/ce-samples flow 1 --out-dir docs/samples

acceptance:
	$(PY) -m pytest tests/test_acceptance.py tests/test_traceability.py -q

check:
	$(PY) tools/cli.py --data-dir $(DATA) check

dist:
	$(PY) installer/build_package.py --out build/dist

backup:
	$(PY) -c "import sys; sys.path.insert(0,'core'); from ce.service import Engine; \
	  print(Engine(data_dir='$(DATA)').backup('backup.zip'))"

clean:
	rm -rf .pytest_cache **/__pycache__ __pycache__ build dist
