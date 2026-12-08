import {
  BarChart3,
  Clock,
  SearchCheck,
  FileText,
  Film,
  Globe,
  Image as ImageIcon,
  Info,
  LayoutDashboard,
  Link2,
  type LucideIcon,
} from "lucide-react";

export interface NavItemConfig {
  to: string;
  label: string;
  end?: boolean;
  icon: LucideIcon;
  title: string;
  subtitle: string;
}

export const PRIMARY_NAV_ITEMS: readonly NavItemConfig[] = [
  {
    to: "/",
    label: "Overview",
    end: true,
    icon: LayoutDashboard,
    title: "Overview",
    subtitle: "Counts and system status",
  },
  {
    to: "/analyze/text",
    label: "Text analysis",
    icon: FileText,
    title: "Text analysis",
    subtitle: "Check a claim or article",
  },
  {
    to: "/verify",
    label: "Verify a claim",
    icon: SearchCheck,
    title: "Verify a claim",
    subtitle: "Check cited evidence",
  },
  {
    to: "/analyze/url",
    label: "URL analysis",
    icon: Link2,
    title: "URL analysis",
    subtitle: "Check a webpage article and fact-checks",
  },
  {
    to: "/analyze/image",
    label: "Image analysis",
    icon: ImageIcon,
    title: "Image analysis",
    subtitle: "Check an image, meme, or screenshot",
  },
  {
    to: "/analyze/video",
    label: "Video analysis",
    icon: Film,
    title: "Video analysis",
    subtitle: "Check a short clip",
  },
  {
    to: "/results",
    label: "Results",
    icon: BarChart3,
    title: "Analysis results",
    subtitle: "Scores and module outputs",
  },
  {
    to: "/map",
    label: "Geography",
    icon: Globe,
    title: "Geographical dashboard",
    subtitle: "Places mentioned in analyzed content",
  },
  {
    to: "/history",
    label: "History",
    icon: Clock,
    title: "History",
    subtitle: "Past analyses",
  },
  {
    to: "/about",
    label: "About",
    icon: Info,
    title: "About project",
    subtitle: "How it works and its limits",
  },
];

export function getRouteMetadata(pathname: string): {
  title: string;
  subtitle: string;
} {
  const matched = PRIMARY_NAV_ITEMS.find((item) =>
    item.end ? pathname === item.to : pathname.startsWith(item.to),
  );
  if (matched) {
    return {
      title: matched.title,
      subtitle: matched.subtitle,
    };
  }
  return {
    title: "Not found",
    subtitle: "",
  };
}
