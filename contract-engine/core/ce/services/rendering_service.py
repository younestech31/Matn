"""Document merge context preparation and preview rendering."""
from __future__ import annotations

from datetime import date
from decimal import Decimal, ROUND_HALF_UP
import os

from .. import authoring, letters, recipes
from ..docx_engine import MergeContext, RenderReport, render
from ..docx_pagination import apply_dynamic_pagination
from ..persons import entity_tags
from .common import EngineError, _fmt_date


class RenderingServiceMixin:
    def _office_values(self) -> dict[str, str]:
        o = self.office.get_office()
        return {
            "office_name": o["name_ar"],
            "office_name_fr": o["name_fr"],
            "office_addr": o["addr_ar"],
            "office_addr_fr": o["addr_fr"],
            "office_wilaya": o["wilaya"],
            "office_baladia": o["baladia"],
            "office_tasjil": o["tasjil_office"],
            "office_tel": o["tel"],
            "office_fax": o["fax"],
            "office_mail": o["mail"],
            "notaire_name": o["name_ar"],
            "notaire_title": f"الأستاذ/ {o['name_ar']}",
            "notaire_qualite": f"موثق بـ {o['wilaya']}",
            "office_tel_fax": f"{o['tel']} / {o['fax']}".strip(" /"),
        }

    def today(self) -> date:
        """تاريخ اليوم المرجعي لسياق المستندات (قابل للتثبيت بـ CE_TODAY)."""
        pinned = os.environ.get("CE_TODAY", "").strip()
        if pinned:
            try:
                return date.fromisoformat(pinned[:10])
            except ValueError:
                pass
        return date.today()

    def build_context(self, depot_id: int, *, mode: str = "official") -> MergeContext:
        depot = self.depot(depot_id)
        acte = self.actes.by_depot(depot_id)
        type_row = self.types.get(depot["type_acte_id"]) or {}
        today = self.today()
        signing = self.resolve_signing_date(depot_id)
        act_date = signing["date"] or (acte["act_date"] if acte else "")
        values = self._office_values()
        declared_val = Decimal(str(depot["declared_value"] or 0))
        khoms = (declared_val / 5).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        values.update({
            "type_acte": type_row.get("label_ar", ""),
            "nom_acte": type_row.get("label_ar", ""),
            "c_1": depot["party1"],
            "c_2": depot["party2"],
            "party_1": depot["party1"],
            "party_2": depot["party2"],
            "parties": f"بين {depot['party1']} و {depot['party2']}".strip(),
            "act_value": f"{declared_val:,.2f}",
            "declared_value": f"{declared_val:,.2f}",
            "act_value_letters": letters.amount_to_words(declared_val, with_numbers=True),
            "prix_vente": letters.amount_to_words(declared_val, with_numbers=True),
            "khoms_value": letters.amount_to_words(khoms, with_numbers=True),
            "valeur_khoms": letters.amount_to_words(khoms, with_numbers=True),
            # القوالب الرسمية تطبع العملة بنفسها بجانب ${total}
            "total": f"{declared_val:,.2f}",
            "total_chiffre": f"{declared_val:,.2f}",
            "numtolettre": letters.amount_to_words(declared_val, with_numbers=True),
            "totalLettre": letters.amount_to_words(declared_val, with_numbers=True),
            "today_date": today.strftime("%Y/%m/%d"),
            "today_iso": today.isoformat(),
            "today_year": str(today.year),
            "date": today.strftime("%Y/%m/%d"),
            "client_name": depot["party1"],
            "client_n": "",
            "adresse": self.office.get_office()["addr_ar"],
            "boal_text_ar": "",
            "boal_text_fr": "",
            "tasjil_acte": "",
            "tasjil_date": "",
            "tasjil_tax": "",
            "pub_conserv": "",
            "pub_conserv_wilaya": "",
            "pub_tax": "",
        })
        if act_date:
            values.update({
                "date_acte": _fmt_date(act_date),
                "act_date": _fmt_date(act_date),
                "date2lettre_acte": letters.day_month_year_with_digits(act_date),
                "date2lettre_acte_only": letters.date_to_words(act_date, with_numbers=True),
                "anne2lettre_acte": letters.year_to_words(act_date, with_numbers=True),
                "jourmois2lettre_acte": (
                    f"{letters.day_month_to_words(act_date)} ({_fmt_date(act_date)})"
                ),
            })
        elif mode == "working":
            values.update({
                "date_acte": "[تاريخ الإمضاء]",
                "act_date": "[تاريخ الإمضاء]",
                "date2lettre_acte": "[تاريخ الإمضاء]",
                "date2lettre_acte_only": "[تاريخ الإمضاء]",
                "anne2lettre_acte": "[السنة عند الإمضاء]",
                "jourmois2lettre_acte": "[اليوم والشهر عند الإمضاء]",
            })
        else:
            values.update({
                "date_acte": "",
                "act_date": "",
                "date2lettre_acte": "",
                "date2lettre_acte_only": "",
                "anne2lettre_acte": "",
                "jourmois2lettre_acte": "",
            })

        if acte:
            values.update({
                "num_acte": acte["repertoire"],
                "n_anne": str(acte["num"]),
                "n_anne_year": acte["repertoire"],
                "repertoire": f"{acte['year']}/{acte['num']}",
                "repertoire_ar": f"{acte['num']}/{acte['year']}",
                "repertoire_paren": f"({acte['year']}/{acte['num']})",
                # Metadata from SQLite `acte.pages` (indexed register count),
                # NOT dynamic Word layout pagination (which uses OOXML PAGE/NUMPAGES/IF fields).
                "pages_acte": str(acte["pages"]),
                "pages2lettre_acte": f"{letters.number_to_words(acte['pages'])} ({acte['pages']})",
            })
            values.update(self._fiscal_paragraphs(depot, acte, type_row))
            registration = self.integrations.for_acte(acte["id"], "registration")
            if registration:
                reg = registration[-1]
                values.update({
                    "tasjil_acte": f"مسجل بـ{reg['office_name']} تحت رقم {reg['ref_no']}",
                    "tasjil_date": _fmt_date(reg["ref_date"]),
                    "tasjil_tax": f"{reg['tax']:,.2f}",
                })
            publication = self.integrations.for_acte(acte["id"], "publication")
            if publication:
                pub = publication[-1]
                values.update({
                    "pub_conserv": pub["office_name"],
                    "pub_conserv_wilaya": pub["office_name"],
                    "pub_tax": f"{pub['tax']:,.2f}",
                })
        else:
            if mode == "working":
                values.update({
                    "num_acte": "[يُخصَّص عند الفهرسة]",
                    "n_anne": "[قيد الفهرسة]",
                    "n_anne_year": f"[ملف رقم {depot['ref_no']}/{depot['year']}]",
                    "repertoire": "[غير مفهرس بعد]",
                    "repertoire_ar": "[غير مفهرس بعد]",
                    "repertoire_paren": "(غير مفهرس بعد)",
                    "pages_acte": "—",
                    "pages2lettre_acte": "—",
                })
            else:
                values.update({
                    "num_acte": "",
                    "n_anne": "",
                    "n_anne_year": "",
                    "repertoire": "",
                    "repertoire_ar": "",
                    "repertoire_paren": "",
                    "pages_acte": "",
                    "pages2lettre_acte": "",
                })
            values.update(self._fiscal_paragraphs(depot, None, type_row))

        entity_tags_map: dict[str, str] = {}
        for index, name in enumerate((depot["party1"], depot["party2"]), start=1):
            person = self.find_person_by_full_name(name)
            if person:
                entity_tags_map.update(entity_tags(person, prefix=f"party{index}."))
        lists = {"parties": self._party_list(depot)}
        aliases = {
            "today_date": "تاريخ_اليوم",
            "num_acte": "رقم_العقد",
            "type_acte": "نوع_العقد",
            "office_name": "اسم_المكتب",
            "office_addr": "عنوان_المكتب",
            "c_1": "الطرف_الأول",
            "c_2": "الطرف_الثاني",
            "act_value": "قيمة_العقد",
        }
        draft = self.brouillons.by_depot(depot_id)
        variables = self.variable_values(depot_id) if draft else {}
        return MergeContext(
            values=values,
            variables=variables,
            entity_tags=entity_tags_map,
            aliases=aliases,
            lists=lists,
        )

    def _party_list(self, depot: dict) -> list[dict]:
        out = []
        for name in [depot["party1"], depot["party2"]]:
            if not name:
                continue
            person = self.find_person_by_full_name(name)
            out.append({
                "name": name,
                "nom": person.last_name if person else "",
                "prenom": person.first_name if person else "",
                "id_number": person.id_number if person else "",
                "paragraph": person.paragraph() if person else name,
            })
        return out

    def _fiscal_paragraphs(
        self, depot: dict, acte: dict | None, type_row: dict
    ) -> dict:
        """Derived composite paragraphs."""
        seller = self.find_person_by_full_name(depot["party1"])
        buyer = self.find_person_by_full_name(depot["party2"])
        ref_line = (
            f"مرجع العقد {acte['repertoire']} بتاريخ {_fmt_date(acte['act_date'])}"
            if acte
            else f"إيداع رقم {depot['ref_no']}/{depot['year']}"
        )
        return {
            "fiscal_par1": (
                f"عقد {type_row.get('label_ar', '')} — "
                f"القيمة المصرحة {float(depot['declared_value']):,.2f} دج"
            ),
            "fiscal_par2": ref_line,
            "fiscal_par3": seller.paragraph() if seller else "",
            "fiscal_par4": buyer.paragraph() if buyer else "",
            "fiscal_par5": letters.amount_to_words(depot["declared_value"], with_numbers=True),
        }

    def template_bytes(self, key: str) -> bytes:
        path = self.lib_dir / f"{key}.docx"
        row = self.templates.by_key(key)
        if not path.exists() or (row and row["status"] != "INSTALLED"):
            raise EngineError(f"القالب «{key}» غير مثبّت — راجع المكتبة")
        return path.read_bytes()

    def render_preview(
        self,
        depot_id: int,
        template_key: str = "acte",
        mode: str = "official",
        *,
        apply_pagination: bool | None = None,
    ) -> tuple[bytes, RenderReport]:
        recipe = recipes.get_recipe(template_key)
        context = self.build_context(depot_id, mode=mode)
        clauses = self._clauses_for(depot_id) if recipe.include_clauses else []
        payload, report = render(self.template_bytes(template_key), context, clauses)
        should_paginate = (
            recipe.pagination_policy == "arabic_ordinal_footer"
            if apply_pagination is None
            else apply_pagination
        )
        if should_paginate:
            payload, _pag_meta = apply_dynamic_pagination(
                payload, policy=recipe.pagination_policy
            )
        return payload, report

    def _clauses_for(self, depot_id: int) -> list[dict]:
        draft = self.brouillons.by_depot(depot_id)
        markdown = draft["markdown"] if draft else ""
        return authoring.to_clauses(
            markdown,
            self.variable_values(depot_id),
            excluded_positions=self.exclusions(depot_id),
        )
