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

export function PrintIcon({ size }: IconProps) {
  return (
    <SvgIcon size={size}>
      <path d="M6 9V3h12v6" />
      <path d="M6 18H4a2 2 0 0 1-2-2v-5a2 2 0 0 1 2-2h16a2 2 0 0 1 2 2v5a2 2 0 0 1-2 2h-2" />
      <rect x="6" y="14" width="12" height="7" />
    </SvgIcon>
  );
}

export function CopyIcon({ size }: IconProps) {
  return (
    <SvgIcon size={size}>
      <rect x="9" y="9" width="12" height="12" rx="2" />
      <path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1" />
    </SvgIcon>
  );
}

export function MoreIcon({ size }: IconProps) {
  return (
    <SvgIcon size={size}>
      <circle cx="12" cy="5" r="1.4" fill="currentColor" stroke="none" />
      <circle cx="12" cy="12" r="1.4" fill="currentColor" stroke="none" />
      <circle cx="12" cy="19" r="1.4" fill="currentColor" stroke="none" />
    </SvgIcon>
  );
}

export function CodeIcon({ size }: IconProps) {
  return (
    <SvgIcon size={size}>
      <path d="m8 7-5 5 5 5M16 7l5 5-5 5M14 4l-4 16" />
    </SvgIcon>
  );
}

export function GridIcon({ size }: IconProps) {
  return (
    <SvgIcon size={size}>
      <rect x="3" y="3" width="7" height="7" rx="1.5" />
      <rect x="14" y="3" width="7" height="7" rx="1.5" />
      <rect x="3" y="14" width="7" height="7" rx="1.5" />
      <rect x="14" y="14" width="7" height="7" rx="1.5" />
    </SvgIcon>
  );
}

export function EyeIcon({ size }: IconProps) {
  return (
    <SvgIcon size={size}>
      <path d="M2 12s3.8-6.5 10-6.5S22 12 22 12s-3.8 6.5-10 6.5S2 12 2 12Z" />
      <circle cx="12" cy="12" r="2.8" />
    </SvgIcon>
  );
}

export function LinkIcon({ size }: IconProps) {
  return (
    <SvgIcon size={size}>
      <path d="M10 13a5 5 0 0 0 7.5.5l2.5-2.5a5 5 0 0 0-7-7l-1.5 1.5" />
      <path d="M14 11a5 5 0 0 0-7.5-.5L4 13a5 5 0 0 0 7 7l1.5-1.5" />
    </SvgIcon>
  );
}

export function HelpIcon({ size }: IconProps) {
  return (
    <SvgIcon size={size}>
      <circle cx="12" cy="12" r="9" />
      <path d="M9.5 9.2a2.7 2.7 0 0 1 5.2.9c0 1.8-2.7 2.3-2.7 3.9" />
      <circle cx="12" cy="17.2" r="0.8" fill="currentColor" stroke="none" />
    </SvgIcon>
  );
}

export function BoldIcon({ size }: IconProps) {
  return (
    <SvgIcon size={size}>
      <path d="M7 5h6a3.5 3.5 0 0 1 0 7H7zM7 12h7a3.5 3.5 0 0 1 0 7H7z" />
    </SvgIcon>
  );
}

export function BracesIcon({ size }: IconProps) {
  return (
    <SvgIcon size={size}>
      <path d="M8 4H7a2 2 0 0 0-2 2v4a2 2 0 0 1-2 2 2 2 0 0 1 2 2v4a2 2 0 0 0 2 2h1" />
      <path d="M16 4h1a2 2 0 0 1 2 2v4a2 2 0 0 0 2 2 2 2 0 0 0-2 2v4a2 2 0 0 1-2 2h-1" />
    </SvgIcon>
  );
}

export function MinusIcon({ size }: IconProps) {
  return (
    <SvgIcon size={size}>
      <path d="M5 12h14" />
    </SvgIcon>
  );
}

export function SettingsIcon({ size }: IconProps) {
  return (
    <SvgIcon size={size}>
      <circle cx="12" cy="12" r="3" />
      <path d="M19.4 15a1.65 1.65 0 0 0 .3 1.8l.1.1a2 2 0 1 1-2.8 2.8l-.1-.1a1.65 1.65 0 0 0-1.8-.3 1.65 1.65 0 0 0-1 1.5V21a2 2 0 1 1-4 0v-.1a1.65 1.65 0 0 0-1-1.5 1.65 1.65 0 0 0-1.8.3l-.1.1a2 2 0 1 1-2.8-2.8l.1-.1a1.65 1.65 0 0 0 .3-1.8 1.65 1.65 0 0 0-1.5-1H3a2 2 0 1 1 0-4h.1a1.65 1.65 0 0 0 1.5-1 1.65 1.65 0 0 0-.3-1.8l-.1-.1a2 2 0 1 1 2.8-2.8l.1.1a1.65 1.65 0 0 0 1.8.3H9a1.65 1.65 0 0 0 1-1.5V3a2 2 0 1 1 4 0v.1a1.65 1.65 0 0 0 1 1.5 1.65 1.65 0 0 0 1.8-.3l.1-.1a2 2 0 1 1 2.8 2.8l-.1.1a1.65 1.65 0 0 0-.3 1.8V9a1.65 1.65 0 0 0 1.5 1H21a2 2 0 1 1 0 4h-.1a1.65 1.65 0 0 0-1.5 1Z" />
    </SvgIcon>
  );
}

export function WarnIcon({ size }: IconProps) {
  return (
    <SvgIcon size={size}>
      <path d="M10.3 3.9 2.4 17.6A2 2 0 0 0 4.1 20.5h15.8a2 2 0 0 0 1.7-2.9L13.7 3.9a2 2 0 0 0-3.4 0Z" />
      <path d="M12 9.5v4.5M12 17.2h.01" />
    </SvgIcon>
  );
}

export function ChevronDownIcon({ size }: IconProps) {
  return (
    <SvgIcon size={size}>
      <path d="m6 9 6 6 6-6" />
    </SvgIcon>
  );
}

export function ArrowUpIcon({ size }: IconProps) {
  return (
    <SvgIcon size={size}>
      <path d="M12 19V5M6 11l6-6 6 6" />
    </SvgIcon>
  );
}

export function ArrowDownIcon({ size }: IconProps) {
  return (
    <SvgIcon size={size}>
      <path d="M12 5v14M6 13l6 6 6-6" />
    </SvgIcon>
  );
}

export function TrashIcon({ size }: IconProps) {
  return (
    <SvgIcon size={size}>
      <path d="M4 7h16M10 11v6M14 11v6M6 7l1 13a2 2 0 0 0 2 2h6a2 2 0 0 0 2-2l1-13M9 7V4h6v3" />
    </SvgIcon>
  );
}

export function NextArrowIcon({ size }: IconProps) {
  return (
    <SvgIcon size={size}>
      <path d="m15 6-6 6 6 6" />
    </SvgIcon>
  );
}

export function AlignIcon({ align, size }: IconProps & { align?: string }) {
  if (align === 'justify') {
    return (
      <SvgIcon size={size}>
        <path d="M4 6h16M4 10h16M4 14h16M4 18h16" />
      </SvgIcon>
    );
  }
  if (align === 'center') {
    return (
      <SvgIcon size={size}>
        <path d="M4 6h16M7 10h10M5 14h14M8 18h8" />
      </SvgIcon>
    );
  }
  if (align === 'left') {
    return (
      <SvgIcon size={size}>
        <path d="M4 6h16M4 10h10M4 14h14M4 18h9" />
      </SvgIcon>
    );
  }
  return (
    <SvgIcon size={size}>
      <path d="M4 6h16M10 10h10M6 14h14M11 18h9" />
    </SvgIcon>
  );
}

