interface IconProps {
  size?: number;
}

function SvgIcon({ size = 16, children }: IconProps & { children: React.ReactNode }) {
  return (
    <svg
      className="ic"
      width={size}
      height={size}
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth={1.8}
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      {children}
    </svg>
  );
}

export function ClockIcon({ size }: IconProps) {
  return (
    <SvgIcon size={size}>
      <circle cx="12" cy="12" r="9" />
      <path d="M12 7v5l3 2" />
    </SvgIcon>
  );
}

export function PlusIcon({ size }: IconProps) {
  return (
    <SvgIcon size={size}>
      <path d="M12 5v14M5 12h14" />
    </SvgIcon>
  );
}

export function HouseIcon({ size }: IconProps) {
  return (
    <SvgIcon size={size}>
      <path d="M3 10.5 12 3l9 7.5" />
      <path d="M5 9.5V20h14V9.5" />
      <path d="M9 20v-6h6v6" />
    </SvgIcon>
  );
}

export function DocIcon({ size }: IconProps) {
  return (
    <SvgIcon size={size}>
      <path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z" />
      <path d="M14 2v6h6M8 13h8M8 17h5" />
    </SvgIcon>
  );
}

export function ListCheckIcon({ size }: IconProps) {
  return (
    <SvgIcon size={size}>
      <path d="M10 6h11M10 12h11M10 18h11" />
      <path d="m3 6 1.5 1.5L7 5M3 12l1.5 1.5L7 11M3 18l1.5 1.5L7 17" />
    </SvgIcon>
  );
}

export function CheckCircleIcon({ size }: IconProps) {
  return (
    <SvgIcon size={size}>
      <circle cx="12" cy="12" r="9" />
      <path d="m8.5 12.5 2.5 2.5 4.5-5" />
    </SvgIcon>
  );
}

export function PenIcon({ size }: IconProps) {
  return (
    <SvgIcon size={size}>
      <path d="M12 20h9" />
      <path d="M16.5 3.5a2.1 2.1 0 0 1 3 3L7 19l-4 1 1-4Z" />
    </SvgIcon>
  );
}

export function DateIcon({ size }: IconProps) {
  return (
    <SvgIcon size={size}>
      <rect x="3" y="4" width="18" height="17" rx="2" />
      <path d="M16 2v4M8 2v4M3 10h18" />
    </SvgIcon>
  );
}

export function ScalesIcon({ size }: IconProps) {
  return (
    <SvgIcon size={size}>
      <path d="M12 3v18M7 21h10M4 7h16" />
      <path d="m6 7-3 7h6zM18 7l-3 7h6z" />
    </SvgIcon>
  );
}

export function CloseIcon({ size }: IconProps) {
  return (
    <SvgIcon size={size}>
      <path d="M18 6 6 18M6 6l12 12" />
    </SvgIcon>
  );
}

export function SearchIcon({ size }: IconProps) {
  return (
    <SvgIcon size={size}>
      <circle cx="11" cy="11" r="7" />
      <path d="m20 20-3.5-3.5" />
    </SvgIcon>
  );
}

export function UsersIcon({ size }: IconProps) {
  return (
    <SvgIcon size={size}>
      <path d="M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2" />
      <circle cx="9" cy="7" r="4" />
      <path d="M22 21v-2a4 4 0 0 0-3-3.87" />
      <path d="M16 3.13a4 4 0 0 1 0 7.75" />
    </SvgIcon>
  );
}

export function FolderIcon({ size }: IconProps) {
  return (
    <SvgIcon size={size}>
      <path d="M3 7V5a2 2 0 0 1 2-2h5l2.5 3H19a2 2 0 0 1 2 2v2 M3 7v11a2 2 0 0 0 2 2h13a2 2 0 0 0 2-1.6l2-8a1 1 0 0 0-1-1.3H7a2 2 0 0 0-2 1.6L3.3 18" />
    </SvgIcon>
  );
}

export function SaveIcon({ size }: IconProps) {
  return (
    <SvgIcon size={size}>
      <path d="M4 3h12l5 5v11a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V5a2 2 0 0 1 1-2ZM7 3v6h9V3M7 21v-8h10v8" />
    </SvgIcon>
  );
}

export function DownloadIcon({ size }: IconProps) {
  return (
    <SvgIcon size={size}>
      <path d="M12 3v12m-5-5 5 5 5-5M4 15v4a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-4" />
    </SvgIcon>
  );
}

export function UploadIcon({ size }: IconProps) {
  return (
    <SvgIcon size={size}>
      <path d="M12 16V3m-5 5 5-5 5 5M4 15v4a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-4" />
    </SvgIcon>
  );
}

export function UndoIcon({ size }: IconProps) {
  return (
    <SvgIcon size={size}>
      <path d="M9 5 4 10l5 5m-5-5h10c4.5 0 6 2.5 6 5.3S18 20 14 20h-3" />
    </SvgIcon>
  );
}

export function ListIcon({ size }: IconProps) {
  return (
    <SvgIcon size={size}>
      <path d="M4 6h12M4 12h12M4 18h12M20 6h.1M20 12h.1M20 18h.1" />
    </SvgIcon>
  );
}
