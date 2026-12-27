type IconProps = { className?: string };

function Icon({ className, children }: IconProps & { children: React.ReactNode }) {
  return (
    <svg
      aria-hidden="true"
      viewBox="0 0 24 24"
      className={className}
      fill="none"
      stroke="currentColor"
      strokeWidth={1.8}
      strokeLinecap="round"
      strokeLinejoin="round"
    >
      {children}
    </svg>
  );
}

export const SearchIcon = (props: IconProps) => (
  <Icon {...props}>
    <circle cx="10.5" cy="10.5" r="6.5" strokeWidth={2.6} />
    <path d="M15.5 15.5 L21 21" strokeWidth={2.6} />
  </Icon>
);

export const SubwayIcon = (props: IconProps) => (
  <Icon {...props}>
    <rect x="5" y="3" width="14" height="14" rx="3" />
    <path d="M5 10 H19 M8.5 13.6 h.1 M15.4 13.6 h.1 M8 17 L6 21 M16 17 L18 21" />
  </Icon>
);

export const CarIcon = (props: IconProps) => (
  <Icon {...props}>
    <path d="M4 16 V11 L6 6 H18 L20 11 V16Z M4 11 H20 M7 16 V19 M17 16 V19 M7.4 13.5 h.1 M16.5 13.5 h.1" />
  </Icon>
);

export const EventIcon = (props: IconProps) => (
  <Icon {...props}>
    <rect x="4" y="4" width="16" height="13" rx="1" />
    <path d="M4 14 L9 9.5 L13 13 L15.5 11 L20 14 M9 21 L12 17 L15 21" />
  </Icon>
);

export const BikeIcon = (props: IconProps) => (
  <Icon {...props}>
    <circle cx="6" cy="16" r="3.6" />
    <circle cx="18" cy="16" r="3.6" />
    <path d="M6 16 L9.5 8.5 H15 L18 16 M9.5 8.5 L12.5 16 L15 8.5 M14 5.5 H16.5 M8 6.5 H11" />
  </Icon>
);

export const PinIcon = (props: IconProps) => (
  <Icon {...props}>
    <path d="M12 21 C6 14.5 5 12 5 9.5 a7 7 0 0 1 14 0 C19 12 18 14.5 12 21Z" strokeWidth={2.2} />
    <circle cx="12" cy="9.5" r="2.4" strokeWidth={2.2} />
  </Icon>
);

export const CheckIcon = (props: IconProps) => (
  <Icon {...props}>
    <path d="M5 12.5 L10 17.5 L19 7" strokeWidth={2.8} />
  </Icon>
);

export const PreviousIcon = (props: IconProps) => (
  <Icon {...props}>
    <path d="M15 5 L8 12 L15 19" strokeWidth={2.6} />
  </Icon>
);

export const NextIcon = (props: IconProps) => (
  <Icon {...props}>
    <path d="M9 5 L16 12 L9 19" strokeWidth={2.6} />
  </Icon>
);

export const SendIcon = (props: IconProps) => (
  <Icon {...props}>
    <path d="M12 19 L12 5 M6 11 L12 5 L18 11" strokeWidth={2.6} />
  </Icon>
);

export const CloseIcon = (props: IconProps) => (
  <Icon {...props}>
    <path d="M6 6 L18 18 M18 6 L6 18" strokeWidth={2.4} />
  </Icon>
);

export const FollowIcon = (props: IconProps) => (
  <Icon {...props}>
    <path d="M5 4 L5 12 Q5 15 8 15 L19 15 M15 10.5 L19.5 15 L15 19.5" strokeWidth={2.4} />
  </Icon>
);

export const ChatIcon = (props: IconProps) => (
  <Icon {...props}>
    <path d="M12 4 C7 4 3 7.2 3 11.3 C3 13.7 4.3 15.8 6.5 17.1 L6 20.5 L9.8 18.4 C10.5 18.5 11.2 18.6 12 18.6 C17 18.6 21 15.4 21 11.3 C21 7.2 17 4 12 4Z" strokeWidth={2.2} />
    <path d="M8.5 11.3 L8.5 11.3 M12 11.3 L12 11.3 M15.5 11.3 L15.5 11.3" strokeWidth={2.6} />
  </Icon>
);

export const ExpandIcon = (props: IconProps) => (
  <Icon {...props}>
    <path d="M14 4 L20 4 L20 10 M20 4 L13.5 10.5 M10 20 L4 20 L4 14 M4 20 L10.5 13.5" strokeWidth={2.2} />
  </Icon>
);

export const PlusIcon = (props: IconProps) => (
  <Icon {...props}>
    <path d="M12 5 L12 19 M5 12 L19 12" strokeWidth={2.4} />
  </Icon>
);

export const MinusIcon = (props: IconProps) => (
  <Icon {...props}>
    <path d="M5 12 L19 12" strokeWidth={2.4} />
  </Icon>
);

export const MapIcon = (props: IconProps) => (
  <Icon {...props}>
    <path d="M3.5 6.5 L9 4 L15 6.5 L20.5 4 L20.5 17.5 L15 20 L9 17.5 L3.5 20Z M9 4 L9 17.5 M15 6.5 L15 20" strokeWidth={2.2} />
  </Icon>
);

export const ListIcon = (props: IconProps) => (
  <Icon {...props}>
    <path d="M9 6 L20 6 M9 12 L20 12 M9 18 L20 18 M4.5 6 h.1 M4.5 12 h.1 M4.5 18 h.1" strokeWidth={2.4} />
  </Icon>
);
