(function (root, factory) {
  const api = factory();
  if (typeof module === 'object' && module.exports) module.exports = api;
  else root.MatnTemplates = api;
})(globalThis, function () {
  'use strict';
  function fld(id, label, kind, group, value = '', required = true) {
    return { id, label, kind, group, value, required };
  }
  const block = (id, title, text) => ({ id, title, text, align: 'right' });
  function sale() {
    return {
      title: 'عقد بيع عقار',
      ref: 'MTN-2026-001',
      sample: true,
      fields: [
        fld('seller', 'اسم البائع', 'person', 'الأطراف', 'سمير نوري'),
        fld('buyer', 'اسم المشتري', 'person', 'الأطراف', 'ليلى مراد'),
        fld('city', 'مدينة التحرير', 'text', 'بيانات العقد', 'وهران'),
        fld('date', 'تاريخ التحرير', 'date', 'بيانات العقد', '2026-12-12'),
        fld('address', 'عنوان العقار', 'text', 'العقار', 'حيّ الصفاء، وهران'),
        fld('area', 'المساحة', 'area', 'العقار', '125'),
        fld('price', 'ثمن البيع', 'money', 'تفاصيل البيع', '12500000'),
        fld('delivery', 'تاريخ التسليم', 'date', 'تفاصيل البيع', '2027-01-15'),
      ],
      sections: [
        block(
          'parties',
          'أطراف العقد',
          'حُرّرت هذه المسوّدة بمدينة {{city}} بتاريخ {{date}}، بين كلّ من:\n**الطرف الأول:** {{seller}}، ويُشار إليه فيما يلي بـ«البائع».\n**الطرف الثاني:** {{buyer}}، ويُشار إليه فيما يلي بـ«المشتري».',
        ),
        block(
          'purpose',
          'موضوع البيع',
          'اتّفق {{seller}} و{{buyer}} على بيع العقار المبيّن في البند التالي، وفق الشروط الواردة في هذه المسوّدة.',
        ),
        block(
          'property',
          'تعيين العقار',
          'يتعلّق البيع بشقّة سكنية تقع في {{address}}، تبلغ مساحتها الإجمالية {{area}}. تُراجع بيانات التعيين على ضوء مستندات الملكية.',
        ),
        block(
          'payment',
          'الثمن وطريقة الدفع',
          'حُدّد الثمن الإجمالي للعقار بمبلغ {{price}}. يتعيّن على الطرفين تحديد طريقة الدفع وإرفاق ما يثبتها قبل اعتماد الصيغة النهائية.',
        ),
        block(
          'handover',
          'تسليم العقار',
          'يُقترح أن يسلّم {{seller}} مفاتيح العقار إلى {{buyer}} بتاريخ {{delivery}}، مع إثبات حالة العقار عند التسليم.',
        ),
        block(
          'review',
          'أحكام ختامية',
          'تُعرض هذه الصيغة على الطرفين للمراجعة. لا تمثّل هذه المسوّدة توثيقًا للبيع ولا إثباتًا لانتقال الملكية.',
        ),
      ],
    };
  }
  function rent() {
    return {
      title: 'عقد إيجار سكني',
      ref: '',
      sample: false,
      fields: [
        fld('owner', 'اسم المؤجر', 'person', 'الأطراف'),
        fld('tenant', 'اسم المستأجر', 'person', 'الأطراف'),
        fld('address', 'عنوان السكن', 'text', 'العين المؤجرة'),
        fld('rooms', 'عدد الغرف', 'number', 'العين المؤجرة'),
        fld('start', 'بداية الإيجار', 'date', 'مدة الإيجار'),
        fld('duration', 'مدة الإيجار', 'duration', 'مدة الإيجار'),
        fld('rent', 'الإيجار الشهري', 'money', 'الأجرة'),
      ],
      sections: [
        block('parties', 'أطراف الإيجار', 'تتعلّق هذه المسوّدة بالمؤجر {{owner}} والمستأجر {{tenant}}.'),
        block('place', 'وصف السكن', 'محلّ الإيجار سكن بعنوان {{address}}، وعدد غرفه {{rooms}}.'),
        block('duration', 'مدة الإيجار', 'يقترح الطرفان مدة قدرها {{duration}} تبدأ بتاريخ {{start}}.'),
        block(
          'rent',
          'الأجرة',
          'الأجرة الشهرية المقترحة هي {{rent}}. تُستكمل شروط الأداء والضمان بعد المراجعة.',
        ),
        block('handover', 'حالة السكن', 'يُعدّ {{owner}} و{{tenant}} محضرًا يصف حالة السكن عند التسليم.'),
      ],
    };
  }
  function debt() {
    return {
      title: 'إقرار بدين',
      ref: '',
      sample: false,
      fields: [
        fld('debtor', 'اسم المدين', 'person', 'الأطراف'),
        fld('lender', 'اسم الدائن', 'person', 'الأطراف'),
        fld('total', 'قيمة الدين', 'money', 'الدين'),
        fld('due', 'الأجل المقترح', 'date', 'الدين'),
        fld('ref', 'مرجع المستند', 'code', 'المرفقات'),
      ],
      sections: [
        block(
          'persons',
          'الأطراف',
          'تتعلّق مسوّدة الإقرار بكلّ من {{debtor}} بصفته المدين و{{lender}} بصفته الدائن.',
        ),
        block(
          'amount',
          'مبلغ الدين',
          'تبلغ قيمة الدين محلّ المراجعة {{total}} وفق المستند ذي المرجع {{ref}}.',
        ),
        block(
          'due',
          'الأجل والوفاء',
          'تاريخ الوفاء المقترح هو {{due}}. تُستكمل كيفية الأداء بين {{debtor}} و{{lender}} قبل اعتماد أي اتفاق.',
        ),
        block(
          'review',
          'المراجعة',
          'تُراجع هوية الطرفين وأصل الدين والمستندات المؤيدة قبل توقيع أي محرّر.',
        ),
      ],
    };
  }
  function blank() {
    return {
      title: 'مسوّدة جديدة',
      ref: '',
      sample: false,
      fields: [],
      sections: [block('first', 'موضوع العقد', '')],
    };
  }
  function lab() {
    return {
      title: 'تجربة ربط المتغيرات',
      ref: '',
      sample: true,
      fields: [
        fld('name', 'اسم الطرف', 'person', 'بيانات الاختبار', 'طرف تجريبي ألف'),
        fld('reference', 'مرجع الملف', 'code', 'بيانات الاختبار', 'REF-01'),
      ],
      sections: [
        block('attend', 'حضر', 'الطرف التجريبي: {{name}}.'),
        block('define', 'التعيين', 'مرجع التجربة: {{reference}}.'),
        block('review', 'المراجعة', 'الطرف: {{name}}، المرجع: {{reference}}. بيانات افتراضية لا تُعتمد.'),
      ],
    };
  }
  return { sale, rent, debt, blank, lab };
});
