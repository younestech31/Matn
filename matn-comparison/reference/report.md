# هندسة عكسية سلوكية — محرر العقود وعائلة القوالب

**التاريخ:** 13 ديسمبر 2026 · **اللغة:** العربية RTL · **النطاق:** هندسة عكسية سلوكية وتصميم أصلي قابل للبناء، لا نسخة من المنتج ولا تنفيذ كود منتج.

**الجلسة:** حساب مشغّل متصل؛ النسخة الظاهرة `2.6.49`؛ المحرر `4.x`. استعملت `D1` كاسم مستعار لملف رصد، و`M1` لنموذج فُحص منفصلاً. لم أغيّر بيانات المكتب، ولم أحفظ عقداً أو نموذجاً أو قالباً، ولم أُولّد/أنزّل/أوقّع مخرجاً، ولم أرسل تسجيلًا أو شهرًا. أسماء الأشخاص والمكتب والهواتف والعناوين وقيم الجلسة غير منشورة.

> **النتيجة المختصرة:** المسار المرصود يصل إلى الاستقبال والتحرير والفهرسة ثم التسجيل/الشهر والأرشيف. التوقيع الفعلي، التجميد، التسليم، ونسخ التسجيل/الإشهار المستقلة ليست مثبتة. توجد مكتبة قوالب واستبيان متغيرات، لكن لا دليل على أن كل المخرجات تُسقط من مصدر واحد أو أن الأصل (authoritative original) مُجمّد.

## 1. المنهج والحدود

- رصد سلوكي في جلسة متصلة فقط: DOM، لقطات مقصوصة، وطلبات الشبكة وحزم JS التي حملها المتصفح فعلاً. لا ادعاء برؤية الخادم أو قاعدة البيانات أو صلاحيات غير مرصودة.
- **Observed** = ظهر في واجهة/DOM أو HTTP مباشر؛ **Inferred** = تفسير محدود من JS أو توثيق واجهة دون تنفيذ؛ **Unknown** = غير مثبت. الثقة `high` للأدلة المباشرة، `medium` للعميل/التوثيق، `low` للجهل.
- HAR المعقّم جزئي: **23 مدخلاً** مختارة من الجلسة، منها خمس طلبات AJAX مباشرة، وليس HAR لمسار عقد كامل. لم يُنفّذ الحفظ/التوليد/التوقيع؛ لذلك لا يمكن ادعاء اكتمال المسار.
- منع النسخ الحرفي: لا نص عقد أو بند أو قالب في التقرير. الأمثلة أدناه أصلية وغير قانونية، بسطر واحد لكل دور.
- السياق المسبق من المستخدم ليس اكتشافاً: نحو 240 طبيعة؛ الإصدار 4 أُعلن أبسط من 3 مع إدارة القوالب ويتجه إلى ActaOffice 2027 مع استمارة المتغيرات وسجل المعطيات؛ الأطراف قد تأتي من قارئ الهوية؛ الآثار تشمل المحاسبة والدفاتر والفهرس والأرشيف وPDF يختلف حسب الجهة؛ الفريضة ووثيقة الإعلانات القانونية تكاملات لا قلب المحرر إلا إذا رُبطتا أمامي.

## 2. إجابة السؤال الأول — دورة الحياة (Lifecycle)

### 2.1 ما الذي رُصد فعلاً؟

1. **استقبال الزبون:** حوار إيداع جديد، اختيار طبيعة العقد، تاريخ استقبال، طرف أول مطلوب، طرف ثانٍ اختياري، هواتف، قيمة، ملاحظة، موعد توقيع. اختيار الطبيعة يطلب `ajax/depotacte.php` ويعيد وثائق ونماذج ورسومًا تقديرية. لم يُرسل الإيداع. [E02,E13]
2. **ملف الإيداع:** حالة قابلة للتحرير «ملف ناقص/ملف كامل»، أولوية منخفضة في D1، وموعد توقيع قديم؛ خانة فارغة تلغي الموعد وفق النص. لا دليل على أن «ملف كامل» بوابة توقيع أو فهرسة. [E03,E14,E21]
3. **تحرير العقد:** إصدار 4، نص `acte_v4`، قائمة 32 بنداً، أربعة محددة، فتح ملف من نموذج/عقد سابق/Word، استمارة متغيرات، حفظ، تحميل/فتح. سجل التعديلات وأرشيف التحميلات فارغان لـD1. [E04,E17]
4. **فهرسة العقد:** استمارة مستقلة `action=new_act` مع رقم سنوي، تاريخ، نوع، أطراف، قيمة، صفحات/نسخ، ولاية/محافظة، وديعة، أمر دفع، رهن/مسح/BOAL. التحذير ينص على نقل المرفقات للأرشيف تلقائياً عند فهرسة ملف مُودع؛ لم أختبر النقل. [E08,E18]
5. **التسجيل والشهر والوضعية:** صفحات متابعة مستقلة، مع مخرجات/روابط PDF وحالات فارغة لشهر/ثلاثي الرصد. لا دليل على إرسال تلقائي من المحرر أو على نسخة تسجيل/إشهار مستقلة. [E09,E10,E15]
6. **الأرشيف:** صفحة شهر فارغ، روابط إحصائيات المسح ونسخة احتياطية مقروءة؛ لا دليل على إغلاق عقد أو تجميد أصل. [E19]
7. **التوقيع والتسليم:** رُصد جدول مواعيد وتحديث موعد؛ لم يُرصد حدث توقيع فعلي أو استلام/تسليم. ظهور دور «تسليم المستندات» في قائمة البنود لا يثبت تدفق تسليم. [E21,E25]

| طبيعة العقد | استجابة اختيار الطبيعة | نماذج محفوظة / صنف | وثائق/رسوم مرصودة | الدليل |
|---|---|---|---|---|
| بيع عقار `18` | `option=yes`, `wadi3a=Y` | 9 / 2 | 4 صفحات، نسخة واحدة، مجموع تقديري 21590؛ قائمة وثائق ملكية/هوية | E13/H219 |
| شركة أسهم `137` | `option=yes`, `wadi3a=Y` | 2 / 33 | صفحتان، نسختان، مجموع تقديري 22080؛ محضر تأسيس، تسمية CNRC، مقر، رأس مال | E13/H1568 |
| فريضة `2` | `option=no`, `wadi3a=N` | 0 / 10 | صفحتان، نسخة واحدة، مجموع تقديري 5190؛ شهادات الهالك/الورثة والدفتر العائلي والشهود | E13/H1569 |

الأرقام أعلاه استجابات اختيار طبيعة قبل الحفظ، وليست مبالغ عقد محفوظة. ظهرت أيضاً خيارات بيع عقار بتسجيل مجاني `103` وبدون تسجيل `208`، لكن لم أختبرهما. [E13]

### 2.2 ما الذي يُغلق أو يُولّد؟

| الحدث | ما ظهر | ما لا يثبت | الدليل |
|---|---|---|---|
| حفظ المسودة | زر حفظ وautosave مؤجل 2.5 ثانية في العميل | لا يثبت تجميداً أو أصلاً مرجعياً | E04,E16 |
| ملف كامل | قيمة 0/1 قابلة للتحرير | لا يثبت جاهزية قانونية أو توقيعاً | E14 |
| فهرسة العقد | زر حفظ وتحذير نقل المرفقات | لا حفظ أو نقل فعلي مُنفّذ | E08,E18 |
| موعد التوقيع | حقل و`update_signature_date` | ليس حدث توقيع ولا snapshot | E21 |
| تحميل/فتح | روابط DOCX v3 واستمارتي DOCX v4/PDF للأصل | لا توليد فعلي أو مقارنة مخرجات | E15 |
| التسجيل/الشهر | صفحات متابعة وروابط PDF | لا إرسال فعلي أو نسخة جهة مستقلة | E09,E10 |
| الأرشيف | صفحة ونسخة احتياطية مقروءة | لا إغلاق أو تسليم مثبت | E19 |

### 2.3 مخطط الحالة والفروع

الخط الأزرق مرصود؛ الخط البرتقالي المتقطع مقترح أو غير مثبت. مصدر `stateDiagram-v2`: [lifecycle.mmd](diagrams/lifecycle.mmd).

![دورة حياة العقد](diagrams/lifecycle.svg)

```mermaid
stateDiagram-v2
  direction TB
  [*] --> Intake
  state "استقبال الزبون" as Intake
  state "ملف ناقص" as MissingDocs
  state "تحرير المسودة" as Draft
  state "مراجعة وجاهزية" as Review
  state "موعد التوقيع" as Appointment
  state "توقيع فعلي وتجميد" as Signed
  state "فهرسة العقد" as Index
  state "تسجيل العقود" as Registration
  state "الشهر العقاري" as Publication
  state "أرشيف الملفات" as Archive
  state "تسليم المستند" as Delivery
  state "إلغاء أو إعادة فتح" as Cancel
  state if_docs <<choice>>
  Intake --> if_docs: وثائق كافية؟
  if_docs --> MissingDocs: لا
  MissingDocs --> Intake: استكمال الوثائق
  if_docs --> Draft: نعم
  Draft --> Review: حفظ/مراجعة
  Review --> Draft: تعديل
  Review --> Appointment: جاهز
  Appointment --> Signed: توقيع مثبت (Proposed)
  Signed --> Index: snapshot-at-sign (Proposed)
  Draft --> Index: رابط مباشر مرصود (لا بوابة توقيع مثبتة)
  Index --> Registration: إن لزم
  Index --> Publication: إن لزم
  Registration --> Archive: مراجع/مرفقات
  Publication --> Archive: مراجع/مرفقات
  Archive --> Delivery: إثبات استلام (Proposed)
  Delivery --> [*]
  Draft --> Cancel: إلغاء/إرجاع (Proposed)
  Review --> Cancel: رفض/إرجاع (Proposed)
  Cancel --> [*]
  note right of Signed
    لا دليل على توقيع فعلي أو تجميد في الجلسة
  end note
  note right of Delivery
    لم يُرصد حدث تسليم فعلي
  end note
```

## 3. إجابة السؤال الثاني — عائلة القوالب (Template Family)

### 3.1 ما الذي رُصد؟

- **مكتبة القوالب:** أصل (`acte`)، مرجع (`reference`)، نسخة (`copieActe`)، مستخرج (`extrait`)، شهادة بيع (`attistation`)، إجراء الشهر (`publication`)، وضعية جبائية (`fiscale`). المرجع يُقال إنه ينسخ تنسيقه إلى باقي العقود وWord؛ هذا توثيق واجهة، لا دليل على إسقاط بيانات. [E06]
- **مخرجات المحرر:** DOCX v3 يعرض روابط أصل/مستخرج/هبات/شهر/شهادة/PR4BIS/وديعة/صيغة تنفيذية. DOCX v4 وPDF يعرضان استمارات أصل. رابط الوضعية الجبائية في الحوار بلا `href`. [E15]
- **نسخة التسجيل ونسخة الإشهار:** لم أجد تسمية مستقلة مثبتة. وجود `نسخة العقد` العامة لا يثبت أنهما نفس المخرج. بقيتا `Unknown` في المصفوفة. [E15,E25]
- **إنشاء قالب:** الموجود تخصيص قالب ضمن نوع ثابت، ورفع DOCX ≤1 MB مع فحص وحفظ، ومحرر iframe قالب. لم أجد زر إنشاء نوع قالب مستقل. إنشاء نموذج جديد متاح كواجهة، لكنه ليس قالب Word؛ لم أختبر الحفظ على بيانات المكتب. [E07,E22]
- **الاستمارة الديناميكية:** تكرار اسم المتغير نفسه أنتج حقلين منفصلين في التجربة؛ تغيير الأول لم يزامن الثاني قبل الحفظ. هذا يضعف افتراض «capture once» دون إثبات سلوك الحفظ النهائي. [E05]
- **تعارض مهم:** النموذج M1 فُحص منفصلاً؛ رابط مخرج D1 يحمل معرّف نموذج مختلف. لا أستنتج أن M1 هو مصدر D1. [E24]

### 3.2 جرد المخرجات المرصودة

`Observed label only` يعني أن التسمية/الرابط ظهر، لا أن المخرج تولّد أو قورِن. `Unknown` يعني أن التسمية المستقلة لم تُرصد. الجرد الكامل في [output_inventory.json](evidence/output_inventory.json).

| ID | المخرج | المكان | الحالة | الدليل |
| --- | --- | --- | --- | --- |
| O01 | المسودة | editor | مرصود كعنوان/رابط فقط | E04 |
| O02 | الأصل (authoritative original) | template/link/form | مرصود كعنوان/رابط فقط | E06,E15 |
| O03 | مستخرج العقد | template/link | مرصود كعنوان/رابط فقط | E06,E15 |
| O04 | نسخة العقد العامة | template | مرصود كعنوان/رابط فقط | E06 |
| O05 | نسخة التسجيل | not observed | Unknown | E25 |
| O06 | نسخة الإشهار | not observed | Unknown | E25 |
| O07 | إجراء الشهر | template/link | مرصود كعنوان/رابط فقط | E06,E15 |
| O08 | الوضعية الجبائية | template/link/module | مرصود كعنوان/رابط فقط | E06,E10,E15 |
| O09 | شهادة البيع | template/link | مرصود كعنوان/رابط فقط | E06,E15 |
| O10 | مستخرج الهبات | template/link | مرصود كعنوان/رابط فقط | E06,E15 |
| O11 | مستخرج الإيجارات | template | مرصود كعنوان/رابط فقط | E06 |
| O12 | شهادة الشراء | template | مرصود كعنوان/رابط فقط | E06 |
| O13 | وصل استلام العقد | template | مرصود كعنوان/رابط فقط | E06 |
| O14 | وصل استلام الوديعة | template/link | مرصود كعنوان/رابط فقط | E06,E15 |
| O15 | وصل حساب العقد | template | مرصود كعنوان/رابط فقط | E06 |
| O16 | طلب PR4BIS | template/link | مرصود كعنوان/رابط فقط | E06,E15 |
| O17 | جدول الإرسال | template | مرصود كعنوان/رابط فقط | E06 |
| O18 | الصيغة التنفيذية | template/link | مرصود كعنوان/رابط فقط | E06,E15 |
| O19 | قيد الرهن | template | مرصود كعنوان/رابط فقط | E06 |
| O20 | BOAL | template | مرصود كعنوان/رابط فقط | E06 |
| O21 | محضر اجتماع | template | مرصود كعنوان/رابط فقط | E06 |
| O22 | إخطار بالزواج | template | مرصود كعنوان/رابط فقط | E06 |
| O23 | صك زبائن | template | مرصود كعنوان/رابط فقط | E06 |
| O24 | صك مكتب | template | مرصود كعنوان/رابط فقط | E06 |
| O25 | بطاقة الدفع بالعربية | template | مرصود كعنوان/رابط فقط | E06 |
| O26 | بطاقة الدفع بالفرنسية | template | مرصود كعنوان/رابط فقط | E06 |
| O27 | قسيمة الإيداع | template | مرصود كعنوان/رابط فقط | E06 |
| O28 | الإحصائيات الفصلية | template | مرصود كعنوان/رابط فقط | E06 |
| O29 | حالة إيداع التسجيل | PDF link | مرصود كعنوان/رابط فقط | E09 |
| O30 | جدول حالات التسجيل | button | مرصود كعنوان/رابط فقط | E09 |
| O31 | وصل إيداع الملف | link href # | مرصود كعنوان/رابط فقط | E03 |
| O32 | الوصل الشكلي | link/form | مرصود كعنوان/رابط فقط | E08 |
| O33 | بطاقة الاستقبال | form | مرصود كعنوان/رابط فقط | E02 |
| O34 | بطاقة إيداع الخزينة | form | مرصود كعنوان/رابط فقط | E02 |
| O35 | الفهرس ومراجع التسجيل والشهر | PDF link | مرصود كعنوان/رابط فقط | E18 |
| O36 | حالة الأرشيف السنوية | button | مرصود كعنوان/رابط فقط | E19 |
| O37 | نسخة احتياطية مقروءة | link | مرصود كعنوان/رابط فقط | E19 |
| O38 | معاينة حساب الفهرس | UI response | استجابة واجهة | E08 |

### 3.3 معجم الحقول (Field Dictionary)

الأسماء أدناه أسماء تقنية مرصودة أو رموز موثقة؛ لا أعتبرها كلها أسماءً موحدة في قاعدة البيانات. القيم الشخصية مُزالة. المعجم الكامل في [field_dictionary.json](evidence/field_dictionary.json)، وقائمة 112 رمزاً/اسماً مستخرجاً من تعليمات القوالب في [template_tokens.json](evidence/template_tokens.json).

| ID | الحقل | الأسماء المرصودة/الرموز | النوع | الطبقة | الثقة | حدود |
| --- | --- | --- | --- | --- | --- | --- |
| F01 | طبيعة العقد | `depot_type_act_id / type_act / type_acte` | enum | Observed | high | type_acte موثق للقالب؛ ربط الاسم بالمعرّف غير مثبت. |
| F02 | تاريخ الاستقبال | `receipt_date` | date | Observed | high | ليس تاريخ التوقيع أو الفهرسة بالضرورة. |
| F03 | تاريخ العقد | `act_date / date_acte` | date | Observed | high | إسقاطه إلى مخرج مولّد غير مثبت. |
| F04 | موعد التوقيع | `depot_date_signateur` | datetime | Observed | high | ليس توقيعاً فعلياً. |
| F05 | رقم الفهرس | `n_anne / num_acte` | integer | Observed | high | الترقيم النهائي والتكرار غير مثبتين. |
| F06 | الطرف الأول | `depot_c1 / c_1` | party_ref / text | Observed | high | هوية الطرف ومصدرها النهائي غير مثبتين. |
| F07 | الطرف الثاني | `depot_c2 / c_2` | party_ref / text | Observed | high | لا دليل على تزامن مع سجل الأشخاص. |
| F08 | قيمة العقد | `depot_value / act_value` | decimal | Observed | high | صيغة الحروف والتقريب غير مثبتين في مخرج. |
| F09 | الصفحات والنسخ | `page / copy / pages_acte / d_page / d_noska` | integer | Observed | high | pages_acte موثق من الفهرس؛ لا دليل على نسخة التسجيل/الإشهار. |
| F10 | حالة اكتمال الملف | `depot_complete` | enum 0/1 | Observed | high | ليس بوابة توقيع مثبتة. |
| F11 | الولاية والمحافظة | `wilaya / mohafada / pub_conserv` | reference | Observed | high | الربط بين المحافظة والجهة غير مثبت. |
| F12 | الوديعة | `wadi3a / wadi3a_prps / wadi3a_value / khoms_value` | flag / percentage / decimal | Observed | high | قواعد الحساب القانونية غير مثبتة. |
| F13 | الرسوم والمجموع | `hisab_* / tasjil_tax / pub_tax / timbre_tax / total` | decimal | Observed | high | إسقاطها إلى مستند غير مثبت؛ الحساب المعروض تجريبي. |
| F14 | نص المسودة | `acte_v4 / new_clause` | markdown/text | Observed | high | النص الفعلي لا يُنشر؛ التزامن بعد الحفظ غير مثبت. |
| F15 | البند/الشرط | `clauseid / title / clause / block / titre` | structured block | Observed | medium | شروط الظهور ومخرجات كل بند غير مثبتة. |
| F16 | المتغيرات | `variable[] / type[] / input[] / note_content` | token/value/type | Observed | high | التزامن والاستبدال النهائي غير مثبتين. |
| F17 | أنواع المتغيرات | `text / number1letter / montant / date / datewithoutletters / dureemois / dureejours / superficie / nae / achkas / chahid / person_moral` | enum | Observed | high | تنفيذ كل نوع على الخادم غير مثبت. |
| F18 | معلومات المكتب | `office_name / office_addr / office_wilaya / office_tel / office_mail` | office profile | Inferred | medium | قيم المكتب لا تُنشر؛ إسقاطها غير مثبت. |
| F19 | معلومات الدفع | `cheq_num / cheque_amount / cheq_tireur / beneficiaire / compte_beneficiaire` | payment | Inferred | medium | لا دفع أو صك فعلي أُنشئ في الرصد. |
| F20 | أصل الملكية والبيع | `asl_milkiya / date_iktissab / prix_iktissab / date_tasjil_origine` | property history | Inferred | medium | مصدرها من عقد أم إدخال يدوي غير مثبت. |
| F21 | موضوع المعاملة والعقار | `objet_transaction / adresse_exacte` | text | Inferred | medium | التحقق من العقار والجهة غير مثبت. |
| F22 | هوية البائع والمشتري | `identite_vendeur / identite_acheteur` | party_ref / text | Inferred | medium | التطابق مع c_1/c_2 غير مثبت. |
| F23 | ثمن البيع والخمس | `prix_vente / khoms_value` | decimal | Inferred | medium | التطابق مع act_value وقاعدة الخمس غير مثبتين. |
| F24 | فقرات الوضعية | `fiscal_par1..fiscal_par5` | paragraph | Inferred | medium | هل تُجمع من البنود أم تُكتب يدوياً غير مثبت. |
| F25 | تاريخ التوليد | `today_date / today_year` | date | Inferred | medium | خطر تغير التاريخ بعد التوقيع؛ لا دليل على snapshot. |
| F26 | مراجع التسجيل/الشهر | `tasjil_acte / tasjil_date / pub_conserv / pub_tax` | reference / date / decimal | Inferred | medium | لا تسجيل/شهر فعلي أُرسل. |
| F27 | مرجع التنسيق | `reference` | template | Inferred | medium | لا دليل على نطاق النسخ أو سلامة التنسيق. |
| F28 | معرّف النموذج/القالب | `modele / act_modele_id / act_templates_type` | id | Observed | high | علاقة النموذج بالمخرج غير مثبتة. |
| F29 | مرفقات الملف | `depot_files[] / depot_upload[]` | attachment[] | Observed | high | نقل فعلي أو تحقق محتوى غير مثبت. |
| F30 | توقيع/تسليم فعلي | `signature_event / delivery_event` | event (proposed) | Unknown | low | لا حالة signed أو delivered مثبتة. |
| F31 | إصدار/تجميد/بصمة | `revision / snapshot_id / hash / idempotency_key` | proposed | Unknown | low | تصميم مقترح فقط؛ لا ادعاء بوجودها في المنتج. |

### 3.4 البنود والشروط والتجميد

جمعت 32 عنواناً في 17 دوراً وظيفياً؛ التكرار ظاهر، لكن شروط الإدراج ومخرجات كل بند غير مثبتة. أربعة مربعات محددة: لا أفسرها كقائمة مخرجات أو كدليل تجميد. الأمثلة التالية أصلية وغير قانونية، بسطر واحد لكل دور. [E04,E17]

| ID | الدور | التكرار | يستهلك | المخرجات | مثال أصلي |
| --- | --- | --- | --- | --- | --- |
| R01 | التعريف بالأطراف | 2 | الأطراف/الصفة/التمثيل | الأصل والمسودة مرشحة؛ باقي المخرجات unknown | يُسجَّل اسم الطرف المعني وفق بيانات الهوية المعتمدة. |
| R02 | الإشهاد | 2 | الأطراف/الواقعة/التاريخ | unknown | يُثبت هذا السطر واقعة محددة دون إضافة تفسير قانوني. |
| R03 | التسجيل | 2 | مرجع/تاريخ/رسوم التسجيل | unknown | يُذكر مرجع التسجيل عند توفره من سجل الإجراء. |
| R04 | التفويض | 2 | الطرف المفوِّض/النطاق | unknown | يُحدد نطاق التفويض فقط وفق البيانات المعتمدة. |
| R05 | التنبيه | 1 | موضوع التنبيه/الطرف | unknown | يُعرض تنبيه تشغيلي مرتبط بالعقد عند استيفاء شرطه. |
| R06 | الموطن | 2 | عنوان الطرف/المحافظة | unknown | يُستخدم العنوان المعتمد للطرف في موضع الموطن. |
| R07 | التأمين | 1 | معلومات التأمين إن وجدت | unknown | يُدرج تأكيد التأمين إذا كان حقله متاحاً للعقد. |
| R08 | الشهر العقاري | 2 | العقار/المحافظة/مرجع الشهر | unknown | يُربط إجراء الشهر بالعقار المحدد دون افتراض اكتماله. |
| R09 | تلاوة القوانين | 2 | مرجع قانوني/تاريخ/حالة التلاوة | unknown | يُثبت سرد المرجع القانوني دون نسخ نصه هنا. |
| R10 | تسليم المستندات | 2 | قائمة مرفقات/مستلم/تاريخ | unknown | يُسجل المستند المسلّم واسم مستلمه في سجل التسليم. |
| R11 | الحالة المدنية | 2 | بيانات الطرف/الصفة | unknown | يُعرض وصف الحالة المدنية من سجل الطرف المعتمد. |
| R12 | الثمن | 2 | act_value/العملة/صيغة المبلغ | unknown | يُستعمل مبلغ العقد المسجل في حقل الثمن. |
| R13 | الملكية والانتفاع | 2 | العقار/الحق/الصفة | unknown | يُربط وصف الحق بالعقار المحدد في سجل المعطيات. |
| R14 | الشروط والتكاليف | 2 | شروط/رسوم/توزيع | unknown | يُعرض شرط التكلفة من قاعدة رسوم معتمدة للعقد. |
| R15 | أصل الملكية | 3 | مرجع سند/تاريخ/مالك سابق | unknown | يُذكر مرجع سند الملكية دون إعادة كتابة السند. |
| R16 | التعيين | 2 | صفة/وظيفة/مرجع | unknown | يُحدد صفة المعيّن وفق البيانات المرتبطة بالعقد. |
| R17 | الإثبات الختامي | 1 | وقائع/تاريخ/تأكيد | unknown | يُختم سجل الوقائع بتأكيد قابل للتدقيق. |

**التجميد المقترح:** الأصل (authoritative original) يجب أن يكون `snapshot-at-sign` غير قابل للكتابة بعد توقيع مثبت، مع إصدارات الحقائق والبنود والقالب و`hash`. أي تصحيح لاحق يُنشئ مراجعة مرتبطة، لا يكتب فوق الأصل. لا دليل أن `حفظ` أو `ملف كامل` أو `فهرسة` يحقق ذلك اليوم. [E21,E25]

## 4. جدول الإسقاط الكامل

الحالات المطلوبة: `verbatim`, `recomputed`, `omitted`, `different-wording`, `snapshot-at-sign`, `unknown`. **قاعدة صارمة:** أي خلية بلا دليل على المخرج الفعلي = `unknown`. توثيق رمز عام لا يثبت استخدامه في مخرج بعينه. لم أُولّد أي مخرج للمقارنة.

- المصفوفة الكاملة: **31 حقلاً × 38 مخرجاً/معاينة = 1178 خلية**، في [projection.html](projection.html) و[CSV](evidence/projection_matrix.csv) و[JSON](evidence/projection_matrix.json).
- `recomputed` مثبت فقط في معاينة حساب الفهرس (`O38`) للرسوم والصفحات/النسخ؛ ليست وثيقة مولّدة. بقية خلايا المخرجات `unknown`، مع تمييز الرموز الموثقة في طبقة Inferred.
- مثال الحساب التجريبي H947: قيمة `1000000` أعادت `d_page=4`, `d_noska=1`, طابع `240`, تسجيل `50000`, شهر `10000`, أتعاب `25000`, TVA `4750`, مجموع `89990`. النص الظاهر يذكر تسجيل نسبي 5%، شهر 1%، وأتعاب 3%/2%/1% حسب الشرائح. لم يُحفظ الفهرس. [E08]
- `verbatim` و`omitted` و`different-wording` و`snapshot-at-sign` موجودة كقيم مسموحة وتصميم مقترح، لا كادعاءات رصد لمخرجات غير مولّدة.

### 4.1 مصفوفة مختصرة للمخرجات الأساسية

| الحقل | O01 المسودة | O02 الأصل (authoritative original) | O03 مستخرج العقد | O04 نسخة العقد العامة | O05 نسخة التسجيل | O06 نسخة الإشهار | O07 إجراء الشهر | O08 الوضعية الجبائية | O09 شهادة البيع |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| F01 — طبيعة العقد | unknown | unknown | unknown | unknown | unknown | unknown | unknown | unknown | unknown |
| F03 — تاريخ العقد | unknown | unknown | unknown | unknown | unknown | unknown | unknown | unknown | unknown |
| F05 — رقم الفهرس | unknown | unknown | unknown | unknown | unknown | unknown | unknown | unknown | unknown |
| F06 — الطرف الأول | unknown | unknown | unknown | unknown | unknown | unknown | unknown | unknown | unknown |
| F07 — الطرف الثاني | unknown | unknown | unknown | unknown | unknown | unknown | unknown | unknown | unknown |
| F08 — قيمة العقد | unknown | unknown | unknown | unknown | unknown | unknown | unknown | unknown | unknown |
| F09 — الصفحات والنسخ | unknown | unknown | unknown | unknown | unknown | unknown | unknown | unknown | unknown |
| F13 — الرسوم والمجموع | unknown | unknown | unknown | unknown | unknown | unknown | unknown | unknown | unknown |
| F25 — تاريخ التوليد | unknown | unknown | unknown | unknown | unknown | unknown | unknown | unknown | unknown |
| F26 — مراجع التسجيل/الشهر | unknown | unknown | unknown | unknown | unknown | unknown | unknown | unknown | unknown |

### 4.2 قواعد إسقاط مقترحة — ليست سلوك المنتج

| ID | المخرج | القاعدة المقترحة | المعنى |
| --- | --- | --- | --- |
| O01 | المسودة | `verbatim` | المسودة تعرض قيم الحقائق المرجعية مع provenance؛ قابلة للتعديل قبل التوقيع. |
| O02 | الأصل (authoritative original) | `snapshot-at-sign` | الأصل المرجعي يُجمد عند التوقيع مع facts/clause/template versions وhash. |
| O03 | مستخرج العقد | `different-wording` | مستخرج مخصص يختار حقائق وبنوداً مسموحاً بها؛ لا نسخ نص كامل تلقائياً. |
| O04 | نسخة العقد العامة | `snapshot-at-sign` | نسخة عامة من الأصل المجمد؛ لا تعديل مستقل للحقائق. |
| O05 | نسخة التسجيل | `snapshot-at-sign` | نسخة تسجيل إن لزمها النظام؛ اختيارها وحقولها يحتاج تأكيد جهة التسجيل. |
| O06 | نسخة الإشهار | `snapshot-at-sign` | نسخة إشهار إن لزمها النظام؛ اختيارها وحقولها يحتاج تأكيد الجهة. |
| O07 | إجراء الشهر | `different-wording` | إجراء الشهر يُنشأ من حقائق العقار/الأطراف وقواعد الجهة؛ لا افتراض نص قانوني. |
| O08 | الوضعية الجبائية | `recomputed` | الوضعية الجبائية تحسب الخمس/الرسوم من حقائق معتمدة مع as_of وrule_version. |
| O09 | شهادة البيع | `different-wording` | شهادة البيع تختصر حقائق البيع وفق قالبها؛ لا نسخ الأصل حرفياً. |
| O15 | وصل حساب العقد | `recomputed` | وصل الحساب يعرض تفصيل الرسوم من نفس حساب الفهرس مع fee_rule_version. |
| O25 | بطاقة الدفع بالعربية | `omitted` | بطاقة الدفع لا تعرض بيانات الهوية/العقار غير اللازمة؛ حجب بحسب السياسة. |
| O29 | حالة إيداع التسجيل | `recomputed` | حالة التسجيل تجمع عقوداً ومرجع إرسال؛ ليست نسخة من نص العقد. |
| O37 | نسخة احتياطية مقروءة | `snapshot-at-sign` | النسخة الاحتياطية تحافظ على artifacts وmanifest؛ لا تعيد توليد محتوى قانوني. |

### 4.3 مخطط الإسقاط

![مخطط الإسقاط](diagrams/projection.svg)

## 5. Copy-paste automation مقابل Single-source projection

| الجانب | ما رُصد | التصميم المقترح |
|---|---|---|
| نسخ عقد سابق | `copy_old_contract` وخيار حذف البنود السابقة | استيراد صريح مع provenance، لا نسخ عشوائي إلى الأصل |
| استيراد Word | `new_act_word` وتبويب Word | Parser إلى حقائق/بنود مع مراجعة بشرية |
| مرجع التنسيق | `reference` يُنسخ تنسيقه وفق الواجهة | Style reference منفصل عن البيانات والنص القانوني |
| متغير مكرر | حقلان مستقلان قبل الحفظ | مفتاح حقيقة واحد، عدة مواضع عرض، تحديث واحد |
| مخرجات متعددة | قوالب وروابط منفصلة | Template Family + Projection Rules + Render Engine |
| تاريخ التوليد | `today_date` موثق كتاريخ توليد/تنزيل | `signed_at` ثابت للأصل؛ `generated_at` في metadata فقط |
| الأصل | لا دليل تجميد | `snapshot-at-sign` مع hash وإصدارات |

**الخلاصة:** لا أصف المنتج بأنه Single-source projection مثبت. ما ظهر أقرب إلى قوالب منفصلة واستيراد/نسخ سابق مع استمارة متغيرات. التصميم المقترح يفصل الحقائق عن النص والتنسيق والمخرجات، ويمنع النسخ اليدوي من أن يصبح مصدراً ثانياً للحقيقة.

## 6. أحداث الأزرار وIdempotency

الجدول الكامل في [events.json](evidence/events.json). غياب مفتاح تكرار في الطلبات المرصودة لا يثبت غيابه في الخادم. تكرار حساب الرسوم لا يثبت تكرار عقد.

| ID | الحدث | المحفز/المسار | المرصود | Idempotency | الدليل |
| --- | --- | --- | --- | --- | --- |
| EV01 | فتح إيداع جديد | click / عرض استمارة | لا إرسال | N/A (read-only UI) | E02 |
| EV02 | اختيار طبيعة | change / POST ajax/depotacte.php | 3 استجابات 200؛ action=new_actdepot ثم action=calcul | Unknown | E02,E13 |
| EV03 | حفظ الإيداع | submit / POST # action=new_actdepot | غير منفذ | Unknown | E02 |
| EV04 | تغيير اكتمال الملف | editable change / ajax/x-depot_c1 | JS يعرّف 0/1 | Unknown | E14 |
| EV05 | حفظ موعد التوقيع | submit / action=update_signature_date | حقل فارغ يلغي الموعد وفق النص | Unknown | E21 |
| EV06 | فتح نموذج/عقد سابق/Word | tab/click / update_depot_modele / copy_old_contract / new_act_word | استمارات ظاهرة؛ حذف البنود السابقة محدد افتراضياً | Unknown | E04 |
| EV07 | توليد استمارة المتغيرات | click / POST ajax/gen_form_clause_v4.php | نص أصلي تجريبي؛ حقلان لرمز مكرر | Unknown | E05 |
| EV08 | حفظ المتغيرات | submit / POST ajax/clause_variable_v4.php | JS يعيد new_clause للمحرر | Unknown | E05 |
| EV09 | تحديد بند | change / POST ajax/update_act_clauses_doucment_v4.php | clauseid/title/clause | Unknown | E17 |
| EV10 | ترتيب البنود | sortable update / POST ajax/clause_draft_position.php | تسلسل مرتب | Unknown | E17 |
| EV11 | حفظ النص | submit / autosave / edit_acte_v4 / update_original_text | autosave 2.5s في JS | Unknown | E16 |
| EV12 | تحميل/فتح مخرج | click / submit / GET /msword_v4 أو POST download_act_v4 / download_act_pdf | روابط/استمارات ظاهرة | Unknown | E15 |
| EV13 | حساب الفهرس | change/blur/keyup/mouseup / POST ajax/hisab.php | 5 طلبات في الرصد؛ action=new_act وaction=calcul | Observed stable repeat for same input; save Unknown | E08 |
| EV14 | حفظ الفهرس | submit / POST # action=new_act | زر يُعطل في JS عند rep/no_bis وفق الكود | Unknown | E08 |
| EV15 | رفع/فحص قالب | file/select/click / POST ajax/validate_template.php / action=upload_tamplate | فحص وفصل رموز XML في JS؛ docx ≤1 MB | Unknown | E22 |
| EV16 | تحرير/حفظ قالب مباشر | click / GET /file_elkatib/onlyoffice_template_frame.php?type=… / POST ajax/onlyoffice_template_save.php | معالجات ظاهرة | Unknown | E22 |
| EV17 | إضافة نموذج جديد | submit / action=new_act_modele | اسم مطلوب وWord اختياري | Unknown | E07 |
| EV18 | تكرار/تحميل/حذف نموذج | click/submit / استمارات نموذج | أزرار ظاهرة | Unknown | E07 |
| EV19 | تسجيل/شهر/وضعية | navigation/click / صفحات مستقلة وروابط PDF | عرض فقط | N/A (read-only navigation) | E09,E10 |
| EV20 | المساعد الذكي | click / POST ajax/acta.php | prompt IDs 1..7 | Unknown | E23 |
| EV21 | توقيع فعلي/تسليم | not observed / لا حدث مثبت | موعد توقيع فقط | Unknown | E21,E25 |

**ملاحظة تقنية:** طلبات `hisab.php` تضمنت حقل `action` مرتين (`new_act` ثم `calcul`) في بعض الطلبات؛ لا أستنتج كيف يفسر الخادم التكرار. زر الفهرسة يُعطل في JS عند `rep/no_bis` وفق الكود، لكن لم أختبر حفظاً مكرراً. [E08]

## 7. المبادئ الثمانية — Keep / Reframe / Drop

| ID | المبدأ | القرار | التبرير | الدليل |
| --- | --- | --- | --- | --- |
| P01 | واجهة عربية RTL وسجل المعطيات | Keep | الإبقاء على العربية RTL واستبيان المتغيرات وسجل المعطيات كواجهة مهنية؛ لا نسخ تصميم المنتج. | E01,E05,E12 |
| P02 | مسار استلام وفهرسة وإجراءات | Keep | الإبقاء على فصل الاستقبال والفهرس والتسجيل والشهر والأرشيف مع حالات واضحة. | E02,E08,E09,E10,E19 |
| P03 | التقاط البيانات مرة واحدة | Reframe | Canonical Facts مع party/asset references وprovenance؛ لا تكرار حقول مستقلة لنفس الحقيقة. | E05,E11 |
| P04 | عائلة القوالب والإسقاط | Reframe | Template Family: قالب لكل مخرج، قواعد إسقاط، ومرجع تنسيق منفصل؛ لا نسخ نص قانوني بين الملفات. | E06,E11,E15 |
| P05 | البنود والشروط | Reframe | Clause Library ببنود مهيكلة وشروط صريحة وإصدارات؛ لا اعتماد على checkbox بلا معنى موثق. | E04,E17 |
| P06 | الأصل والتجميد | Reframe | الأصل (authoritative original) يُجمد عند توقيع مثبت؛ تصحيح لاحق يُنشئ مراجعة مرتبطة لا يكتب فوق الأصل. | E21,E25 |
| P07 | الأحداث والتكرار والتدقيق | Reframe | Idempotency keys، optimistic locking، event log، outbox، audit trail؛ لا استنتاج idempotency من غياب خطأ. | E08,E16,E25 |
| P08 | النسخ والذكاء الاصطناعي | Drop | إسقاط النسخ اليدوي والتزامن الضمني والكتابة التلقائية غير المراجعة؛ AI/OCR اقتراحات فقط مع موافقة بشرية وRBAC. | E04,E05,E23 |

## 8. المعمارية المقترحة (أصلية)

### 8.1 Context

![المعمارية — Context](diagrams/context.svg)

الموثق/الكاتب وموظف الاستقبال يستخدمون واجهة عربية RTL. قارئ الهوية مصدر إدخال اختياري، لا مصدر حقيقة نهائي. التسجيل والمحافظة والضرائب والإعلانات القانونية تكاملات عبر محولات؛ لا أدمجها في قلب المحرر إلا بربط مرصود. `BOAL` ظهر كقالب ومعالج AI، لكن لا إرسال خارجي مُثبت. [E06,E23]

### 8.2 Containers

![المعمارية — Containers](diagrams/containers.svg)

- **واجهة عربية RTL:** تحرير، استمارة متغيرات، سجل معطيات، مراجعة وحالات.
- **API/BFF:** أوامر واستعلامات منفصلة، RBAC، idempotency keys، version checks.
- **Workflow Service:** حالات صريحة؛ موعد توقيع ليس توقيعاً؛ التجميد يحتاج حدث توقيع مثبت.
- **Canonical Facts:** حقائق مُنمّطة مع provenance ومراجع أطراف/عقار، لا تكرار حقول مستقلة.
- **Clause + Template Service:** مكتبة بنود وشروط وإصدارات، عائلة قوالب حسب المخرج والجهة.
- **Projection / Render:** إسقاط حتمي من snapshot أو draft revision إلى DOCX/PDF مع manifest وhash.
- **PostgreSQL + Object Storage:** أحداث/حقائق/إصدارات في قاعدة البيانات؛ ملفات غير قابلة للكتابة في تخزين كائنات.
- **Outbox / Queue + Adapters:** تسجيل/شهر/ضرائب/إعلانات؛ إعادة محاولة لا تكرر الأثر الخارجي.

### 8.3 عقود الدوال المقترحة

هذه توقيعات تصميم أصلية، لا كود منتج ولا ادعاء بوجودها في النظام. التفاصيل في [function_contracts.json](evidence/function_contracts.json).

| الدالة | التوقيع | المخرج | الأخطاء | Idempotency |
| --- | --- | --- | --- | --- |
| `createIntake` | `createIntake(tenantId, actorId, input, idempotencyKey) -> Dossier` | dossierId, status, revision | VALIDATION_ERROR, DUPLICATE_IDEMPOTENCY_KEY, FORBIDDEN | same key + same payload => same dossier; different payload => 409 |
| `upsertFact` | `upsertFact(dossierId, factKey, value, source, expectedVersion) -> FactRevision` | factRevisionId, version | STALE_VERSION, INVALID_TYPE, FROZEN_SNAPSHOT | revision event key; retries return same revision |
| `planClauses` | `planClauses(dossierId, templateFamilyVersion, factsSnapshot) -> ClausePlan` | ordered clause IDs, conditions, missing facts | MISSING_FACT, RULE_CONFLICT | deterministic for same inputs |
| `saveDraft` | `saveDraft(dossierId, expectedVersion, document, idempotencyKey) -> DraftRevision` | draftRevisionId, version | STALE_VERSION, FROZEN_SNAPSHOT | same key returns same revision |
| `renderProjection` | `renderProjection(snapshotOrDraftId, outputType, templateVersion, locale, idempotencyKey) -> Artifact` | artifactId, hash, contentType, provenance | MISSING_FACT, RULE_CONFLICT, TEMPLATE_INVALID | same source+output+template+locale+format returns same artifact |
| `freezeAtSignature` | `freezeAtSignature(dossierId, expectedVersion, signatureEvidence) -> SignedSnapshot` | snapshotId, hash, immutable facts/clause/template versions | NOT_READY, STALE_VERSION, INVALID_SIGNATURE | same signature event key returns same snapshot |
| `indexContract` | `indexContract(snapshotId, indexInput, idempotencyKey) -> IndexRecord` | indexRecordId, fee calculation version | DUPLICATE_INDEX, VALIDATION_ERROR | unique tenant+year+index; same key returns same record |
| `recordDelivery` | `recordDelivery(artifactId, recipient, method, proof, idempotencyKey) -> Delivery` | deliveryId | ARTIFACT_NOT_FOUND, INVALID_PROOF | same proof/key returns same delivery |
| `submitIntegration` | `submitIntegration(snapshotId, destination, payload, idempotencyKey) -> IntegrationJob` | jobId, queued status | UNSUPPORTED_DESTINATION, INVALID_PAYLOAD | outbox + unique job key; retries do not duplicate external side effects |

### 8.4 الجداول المقترحة

التفاصيل في [proposed_tables.json](evidence/proposed_tables.json). القيود الأساسية: عزل المكتب، تفرد رقم الفهرس داخل السنة، عدم تعديل `signed_snapshots`، تفرد artifact حسب snapshot/output/template/format، وتفرد idempotency key.

| الجدول | الأعمدة | PK | القيود |
| --- | --- | --- | --- |
| `tenants` | id, name, locale, timezone | `id` | عزل المكتب وRTL |
| `users_roles` | id, tenant_id, role | `id` | RBAC |
| `dossiers` | id, tenant_id, nature_id, status, received_at, signing_at | `id` | unique tenant+external_ref |
| `parties` | id, tenant_id, party_type, identity_ref | `id` | سجل الأشخاص |
| `dossier_parties` | dossier_id, party_id, role | `dossier_id+party_id+role` | إسناد الأطراف |
| `facts` | id, dossier_id, key, typed_value, provenance, revision | `id` | unique dossier+key+revision |
| `fact_revisions` | id, fact_id, version, actor_id, timestamp, diff | `id` | append-only |
| `clause_library` | id, tenant_id, code, version, body_ref | `id` | لا نص قانوني في التقرير |
| `clause_rules` | id, clause_id, nature_id, condition_json, priority | `id` | شروط صريحة |
| `template_families` | id, tenant_id, nature_id, name | `id` | عائلة مخرجات |
| `template_versions` | id, family_id, output_type, version, object_key, checksum | `id` | immutable |
| `projection_rules` | id, template_version_id, field_key, mode, selector, fallback | `id` | verbatim/recomputed/omitted/different-wording/snapshot-at-sign |
| `draft_revisions` | id, dossier_id, version, document_ref, facts_version | `id` | optimistic locking |
| `signed_snapshots` | id, dossier_id, revision, facts_hash, clauses_hash, template_hash, signed_at | `id` | immutable |
| `artifacts` | id, snapshot_id, output_type, format, template_version_id, hash, object_key | `id` | unique snapshot+output+template+format |
| `deliveries` | id, artifact_id, recipient_ref, method, proof_ref, delivered_at | `id` | idempotent proof key |
| `index_records` | id, dossier_id, year, number, date, fee_rule_version | `id` | unique tenant+year+number |
| `events` | id, tenant_id, aggregate_id, type, payload, actor_id, timestamp | `id` | append-only |
| `outbox` | id, event_id, destination, status, retry_count, idempotency_key | `id` | unique event+destination |
| `integration_jobs` | id, dossier_id, destination, status, external_ref, idempotency_key | `id` | unique destination+key |
| `attachments` | id, dossier_id, object_key, checksum, mime, scan_status | `id` | مرفقات وأرشيف |

## 9. جدول الأدلة ثلاثي الطبقات

كل صف يفرق بين ما ظهر، وما يستنتج بحذر، وما بقي مجهولاً. المصادر التفصيلية في [evidence.json](evidence/evidence.json).

| المحور | Observed | Inferred | Unknown | الثقة |
| --- | --- | --- | --- | --- |
| E01 — الدخول والنسخة | جلسة حساب مكتب متصلة؛ لوحة عربية RTL؛ النسخة الظاهرة 2.6.49 وإعلان ActaOffice 2027. | واجهة المنتج تشير إلى اتجاه تطوير، لا إلى موعد التزام تعاقدي. | صلاحيات جميع الأدوار؛ استمرار الجلسة بعد إعادة تشغيل المتصفح. | high |
| E02 — الاستقبال | استمارة إيداع جديدة؛ الطرف الأول مطلوب؛ تاريخ الاستقبال، الطرف الثاني، الهواتف، القيمة، الملاحظة وموعد التوقيع ظاهرة. | اختيار الطبيعة يغير الوثائق والنماذج والتقدير قبل الحفظ. | هل توجد قواعد تحقق خادمية أخرى؛ هل الإيداع يفتح تحريراً تلقائياً؛ أي صلاحية تغلق الإنشاء. | high |
| E03 — ملف الإيداع | ملف D1 بتاريخ قديم؛ قيمة 0.00؛ ملف ناقص؛ أولوية منخفضة؛ لا مُكلّف أو ملاحظات أو وثائق أو تسبيقات ظاهرة. | التسمية التجريبية لا تكفي لإثبات أن الملف معزول أو آمن للتعديل. | حالة الملف القانونية؛ هل «ملف كامل» شرط توقيع أو فهرسة. | high |
| E04 — المحرر | إصدار 4؛ 32 صف بند؛ عناوين متكررة؛ زر حفظ، فتح ملف، استمارة المتغيرات، تحميل/فتح؛ سجل التعديلات وأرشيف التحميلات فارغان في D1. | الفصل بين تحرير النص وإدارة البنود قد يعكس ترحيل أو تكرار بنود، لا يثبت ذلك. | هل النص والبنود مصدر واحد؛ هل الحفظ يغيّر الأصل؛ ما الذي يكتب في سجل التعديلات. | high |
| E05 — استمارة المتغيرات | نفس الرمز «ثمن البيع» ظهر مرتين فأنتج حقلين؛ تغيير الأول إلى 111 لم يغير الثاني؛ أنواع text/number1letter/montant/date/…/achkas ظاهرة. | تكرار الاسم قد لا يضمن التزامن في الواجهة؛ نوع montant مرشح لصياغة مبلغ بالحروف، دون إثبات. | سلوك الحفظ/الاستبدال في الخادم؛ تزامن القيم بعد الحفظ؛ ما إذا كان النص الناتج يكتب مرة أو عدة مرات. | high |
| E06 — مكتبة القوالب | أصل، مرجع، نسخة، مستخرج، شهادة بيع، إجراء الشهر، وضعية جبائية؛ تبويبات إضافية وباقي الوصولات؛ معظم الصفوف «قالب افتراضي». | المرجع يبدو طبقة تنسيق مشتركة؛ وجود قالب لا يثبت إسقاطاً فعلياً أو توليداً ناجحاً. | هل القوالب منفصلة بياناتياً أم ملفات مستقلة؛ هل يمكن إنشاء نوع قالب جديد؛ ما الذي يُنسخ من المرجع فعلياً. | high |
| E07 — النماذج وإنشاء النموذج | قائمة البيع تعرض 6 صفوف؛ استمارة «إضافة نموذج جديد» ظاهرة؛ اسم مطلوب وWord اختياري؛ النموذج M1 فيه 10 عناوين و542 حرفاً وبلا متغيرات [..]. | الاستمارة متاحة بصرياً، لكن ليس إثباتاً لصلاحية الحفظ أو نجاح إنشاء نموذج. | سبب اختلاف العدد مع الاستقبال؛ هل M1 مرتبط بـD1؛ هل إنشاء قالب مستقل متاح؛ نتيجة الحفظ. | high |
| E08 — الفهرسة والحساب | فهرس D1 غير محفوظ؛ تحذير نقل المرفقات للأرشيف تلقائياً؛ قيمة تجريبية 1000000 أعادت 4 صفحات ونسخة واحدة ومجموع 89990. | حساب الرسوم يُعاد من الخادم عند تغييرات الحقول؛ وجود تحذير لا يثبت النقل فعلياً. | هل الحفظ يمنع التكرار؛ هل الفهرسة تُغلق المسودة؛ أثر نقل المرفقات عند الفشل. | high |
| E09 — التسجيل | شاشة حالات إيداع العقود؛ لا عقود تقتضي الإيداع في الشهر؛ 14 حالة ظاهرة ومجموع غير مدفوع 2342680 دج؛ رابط PDF لحالة موجود. | التسجيل وحدة لاحقة للفهرس، لكن لا دليل على إطلاقها تلقائياً من المحرر. | هل يوجد مخرج «نسخة التسجيل» مستقل؛ هل إرسال الحالة يغلق الأصل؛ هل الرابط يولد وثيقة صحيحة. | high |
| E10 — الشهر والوضعية الجبائية | الشهر: لا عقد في ديسمبر 2026؛ الوضعية: لا عقد للثلاثي الرابع؛ أزرار متابعة/تحميل ظاهرة. | الوضعية والشهر وحدتان مستقلتان عن تحرير النص في ما رُصد. | هل تتغذى من الأصل أو من بيانات الفهرس؛ هل توجد نسخة إشهار مستقلة؛ ما الذي يُرسل للجهة. | high |
| E11 — رموز القوالب | تعليمات تعرض ${block}…${/block}، ${titre}، ${clause}، وحقول عامة/دفع/وضعية؛ today_date موثق كتاريخ توليد وتنزيل الوثيقة. | الرموز تدعم إسقاطاً محتملاً، لكنها لا تثبت التنفيذ على كل مخرج. | هل كل رمز يعمل في كل قالب؛ هل today_date يتغير بعد التوقيع؛ هل فقرات fiscal_par1..5 تُملأ من العقد أو يدوياً. | medium |
| E12 — إصدار المحرر | الحساب يعرض 4؛ الخيارات 3.x و4.x و5.x (ActaOffice Live Editor)؛ اللغة ar والخط Droid Arabic Kufi. | توافر الخيار 5 لا يثبت تفعيله أو انتقالاً كاملاً. | هل الإصدار 5 متاح فعلياً؛ هل يحتفظ بالاستمارة وسجل المعطيات كما في السياق المسبق. | high |
| E13 — فروع اختيار الطبيعة | 18: 9 نماذج محفوظة و2 صنف؛ 137: 2 و33؛ 2: 0 و10. استجابات HTTP 200 مع option/wadi3a مختلفة. | الطبيعة تتحكم في وثائق ورسوم ونماذج مرشحة قبل الإيداع. | هل الأرقام تشمل كل الأنواع؛ سبب اختلاف 9 مقابل 6 في قائمة البيع؛ ما إذا كانت الرسوم تقديراً أم نهائية. | high |
| E14 — اكتمال الملف | depot_complete قابل للتحرير؛ king-elements.js يعرّف 0 ملف ناقص و1 ملف كامل؛ نقطة ajax/x-depot_c1. | قد يكون هذا مؤشراً تشغيلياً لا بوابة قانونية. | هل يغير فهرسة/توقيع/تحميل؛ هل يُسجل تدقيق؛ هل يملك صلاحيات مختلفة. | medium |
| E15 — المخرجات | DOCX v3 روابط أصل/مستخرج/هبات/شهر/شهادة/PR4BIS/وديعة/صيغة تنفيذية؛ DOCX v4 وPDF استمارات أصل؛ الوضعية بلا href في الحوار. | وجود أزرار لا يثبت أن كل مخرج يولد أو أن البيانات تُسقط إليه. | نسخة التسجيل ونسخة الإشهار المستقلتان؛ محتوى المخرجات؛ snapshot-at-sign؛ idempotency. | high |
| E16 — الحفظ التلقائي | كود العميل مؤجل 2.5 ثانية؛ يرسل edit_acte_v4 أو update_original_text إذا كان المحتوى غير فارغ؛ global=false. | قد تحدث طلبات حفظ متعددة أثناء التحرير؛ ليس دليلاً على تكرار عقد. | هل يوجد إصدار/قفل/تعارض؛ هل يُحفظ عند إغلاق الصفحة؛ هل يعالج الخادم idempotency. | medium |
| E17 — البنود والترتيب | 32 عنواناً؛ 4 مربعات محددة؛ معالج يرسل clauseid/title/clause؛ ترتيب عبر sortable. | قد يكون التحديد متعلّقاً بإدراج البند في وثيقة؛ لا نثبت أي مخرج بعينه. | شروط الظهور الفعلية؛ ما إذا كان التحديد يغير النص؛ أثر الترتيب على القالب. | medium |
| E18 — الفهرس العام | 266 خياراً فريداً بالقيمة في select؛ بعض التسميات مكررة؛ شهر ديسمبر فارغ؛ زر فهرسة جديد ظاهر. | عدد الخيارات لا يساوي عدد الطبائع القانونية الفريدة. | سبب اختلافه مع السياق المسبق نحو 240؛ هل القائمة تشمل طبائع مكررة/موروثة/غير مفعلة. | high |
| E19 — الأرشيف | شهر ديسمبر فارغ؛ روابط إحصائيات المسح ونسخة احتياطية مقروءة؛ تحذير الفهرسة ينص على نقل المرفقات. | الأرشيف يبدو لاحقاً للفهرسة في الواجهة، لا يثبت أنه حدث فعلياً. | هل الأرشفة تغلق العقد؛ هل توجد نسخة أصل ثابتة؛ ماذا يحدث عند فشل النقل. | high |
| E20 — الفهرس الرسمي | صفحة مستقلة؛ شهر ديسمبر فارغ؛ النص يعرض مرجعاً تنظيمياً للفهرس اليومي. | الفهرس الرسمي مخرج/دفتر مستقل عن تحرير العقد. | هل يُحدّث تلقائياً؛ هل قابل للتعديل؛ هل يثبت توقيعاً أو تسليماً. | medium |
| E21 — التوقيع والتسليم | جدول مواعيد توقيع؛ استمارة update_signature_date؛ خانة فارغة تلغي الموعد وفق النص. | موعد التوقيع ليس دليلاً على وقوع التوقيع أو تسليم المستند. | زر/حدث توقيع فعلي؛ بوابة تجميد؛ سجل تسليم/استلام؛ أثر التوقيع على المخرجات. | high |
| E22 — إنشاء/تخصيص القالب | حوار رفع docx ≤1 MB؛ فحص وحفظ؛ iframe قالب وsave endpoint ظاهران في JS. | الواجهة متاحة بصرياً لتخصيص نوع موجود؛ لا دليل على إنشاء نوع قالب مستقل. | صلاحية الحفظ الفعلية؛ نتيجة الفحص؛ هل يكتب الخادم ملفاً عند فتح المحرر؛ هل الحفظ ينسخ المرجع. | medium |
| E23 — المساعد الذكي | acta.js محمل؛ prompt IDs 1/2/3/4/5/6/7؛ طلب ajax/acta.php؛ زر مساعد في المحرر. | المساعد قد يقترح أو يحسن؛ ليس دليلاً على مصدر قانوني موثوق. | نتيجة أي prompt؛ ما الذي يُحفظ تلقائياً؛ سلامة البيانات المرسلة. | medium |
| E24 — تعارضات الرصد | 266 خيار واجهة مقابل نحو 240 سياقاً مسبقاً؛ 9 نماذج محفوظة مقابل 6 صفوف؛ النموذج M1 يختلف عن معرّف النموذج في رابط مخرج D1. | الأرقام قد تقيس مستويات مختلفة؛ لا يمكن توحيدها دون دليل. | سبب الاختلافات؛ علاقة النموذج بالمخرج؛ هل توجد صفحات/فلاتر/إصدارات خفية. | medium |
| E25 — حدود الإغلاق والإسقاط | لم يُحفظ عقد/نموذج؛ لم يُولّد/يُنزّل/يُوقّع مخرج؛ لم يُرسل تسجيل/شهر. | لا يمكن استنتاج تجميد أو idempotency من زر أو من غياب خطأ. | snapshot-at-sign، نسخ التسجيل/الإشهار، التسليم، تكرار الطلب، آثار التراجع/الإلغاء، صلاحيات الحفظ. | high |

## 10. تعارضات وحدود مهمة

- **266 مقابل نحو 240:** رصدت 266 خياراً فريداً بالقيمة في قائمة الفهرس، مع تسميات مكررة. لا أستنتج أن عدد الطبائع القانونية الفريدة 266 أو أن السياق المسبق خاطئ. [E18,E24]
- **9 مقابل 6:** استجابة اختيار البيع ذكرت 9 نماذج محفوظة و2 من صنف؛ صفحة النماذج عرضت 6 صفوف. السبب `Unknown`. [E07,E13,E24]
- **M1 مقابل رابط D1:** النموذج المفحوص ليس بالضرورة مصدر الملف أو المخرج؛ معرّف النموذج في رابط المخرج يختلف. [E24]
- **التسمية التجريبية:** D1 كان موسوماً تجريبياً في القائمة لكنه احتوى بيانات قديمة؛ لم أعدّ ذلك دليلاً على بيئة معزولة. [E03]
- **الفريضة والإعلانات:** فريضة رُصدت كطبيعة مع وثائق ونماذج ورسوم؛ BOAL ظهر كقالب ومعالج AI. لا إثبات لتكامل خارجي كامل. [E13,E23]
- **التوقيع والتسليم:** موعد التوقيع وعبارة «تسليم المستندات» في البند لا يثبتان حدثاً فعلياً أو تجميداً. [E21,E25]
- **إنشاء قالب:** تخصيص نوع موجود متاح كواجهة؛ إنشاء نوع قالب مستقل غير مثبت، وحفظ قالب/نموذج لم يُنفّذ على بيانات المكتب. [E07,E22]

## 11. التحقق والفجوات المتبقية

- **المكتمل:** جلسة متصلة، فروع الطبيعة 18/137/2، محرر 4، استمارة متغيرات تجريبية، فهرسة غير محفوظة وحساب تجريبي، مكتبة قوالب ونماذج، تسجيل/شهر/وضعية/أرشيف/فهرس رسمي، وحزم JS المحملة.
- **غير المكتمل:** HAR كامل لمسار عقد من الاستقبال إلى التسليم؛ حفظ/توليد/توقيع/إرسال؛ مقارنة مخرجات فعلية؛ idempotency على الخادم؛ صلاحيات إنشاء/حفظ القالب؛ علاقة النموذج بالمخرج؛ snapshot-at-sign.
- **لإغلاق الفجوات بأمان:** بيئة تجريبية معزولة أو HAR/لقطات معقّمة لمسار حفظ وتوليد وتوقيع وتسليم، مع تكرار الطلب نفسه واختبار متغير مكرر. لا أطلب كلمات مرور ولا أجاوز صلاحيات.

## 12. ملفات التسليم

- [report.html](report.html) — التقرير العربي RTL مع مخططات مضمّنة دون موارد خارجية.
- [report.pdf](report.pdf) — نسخة PDF للطباعة.
- [report.md](report.md) — النسخة النصية.
- [audit.json](audit.json) — ملخص معقّم شامل.
- [audit.schema.json](audit.schema.json) — مخطط تحقق JSON.
- [evidence/session.har](evidence/session.har) — HAR جزئي معقّم (23 مدخلاً).
- [evidence/dom_summary.json](evidence/dom_summary.json) — ملخص DOM آمن.
- [evidence/dom_fragments.json](evidence/dom_fragments.json) — أجزاء DOM معقّمة للمحددات الرئيسية.
- [evidence/screens/](evidence/screens/) — لقطات مقصوصة ومعقّمة.
- [evidence/session-js.zip](evidence/session-js.zip) — 74 حزمة JS حملها المتصفح، مع manifest وSHA-256.
- [evidence/projection_matrix.csv](evidence/projection_matrix.csv) و[projection.html](projection.html) — المصفوفة الكاملة.
- [diagrams/](diagrams/) — مصادر Mermaid وSVG للمخططات.
- [evidence/validation.json](evidence/validation.json) — نتائج تحقق JSON/خصوصية/مصفوفة/HAR.
- [manifest.json](manifest.json) — فهرس الملفات وSHA-256.

**تنبيه:** لا توجد بيانات اعتماد أو cookies أو نصوص عقود/بنود/قوالب في ملفات التسليم. أي ادعاء قانوني أو سلوك خادمي غير مرصود مُصنّف `Unknown`.
