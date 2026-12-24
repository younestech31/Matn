import type { ScreenKey } from '../state/appState';

export interface NavItem {
  key: ScreenKey;
  label: string;
}

export const MAIN_NAV_ITEMS: readonly NavItem[] = [
  { key: 'dashboard', label: 'لوحة القيادة' },
  { key: 'reception', label: 'الاستقبال' },
  { key: 'editor', label: 'تحرير الملف' },
  { key: 'models', label: 'نماذج العقود' },
  { key: 'settings', label: 'الإعدادات' },
];
