"use client";

import { useMutation, useQuery } from "@tanstack/react-query";
import {
  Activity,
  BookText,
  CalendarClock,
  ClipboardList,
  FileText,
  FlaskConical,
  Gauge,
  GraduationCap,
  HeartHandshake,
  House,
  LibraryBig,
  Inbox,
  LogOut,
  type LucideIcon,
  Menu,
  Network,
  MessageCircleQuestion,
  PlugZap,
  TicketCheck,
  Users,
  UserCog,
  UsersRound,
  Waypoints,
  ChartColumn,
  ChartLine,
  Megaphone,
  ScrollText,
  Settings2,
  ShieldCheck,
} from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { type ReactNode, useState } from "react";

import { Logo } from "@/components/logo";
import { Button } from "@/components/ui/button";
import {
  Sheet,
  SheetContent,
  SheetDescription,
  SheetHeader,
  SheetTitle,
  SheetTrigger,
} from "@/components/ui/sheet";
import { isAllowed, useCurrentUser } from "@/features/auth/session";
import { SearchBox } from "@/features/search/search-box";
import { NotificationBell } from "@/features/notifications/notification-bell";
import { Avatar } from "@/features/profile/avatar";
import { useRefreshOnNotification } from "@/features/notifications/queries";
import { api, isSignedOut } from "@/lib/api";
import { roleNames } from "@/lib/format";
import { T, useT } from "@/lib/i18n";
import { useLiveUpdates } from "@/lib/live";
import { announceUser } from "@/lib/session-events";
import { cn } from "@/lib/utils";
import type { AIMode, Permission } from "@/types/api";

type NavItem = {
  href: string;
  label: string;
  icon: LucideIcon;
  /** With a list, one of them is enough. */
  permission?: Permission | Permission[];
};

const NAVIGATION: NavItem[] = [
  { href: "/", label: "Home", icon: House },
  {
    href: "/assistant",
    label: "AI assistant",
    icon: MessageCircleQuestion,
    permission: "assistant.use",
  },
  { href: "/tickets", label: "My tickets", icon: TicketCheck, permission: "tickets.create" },
  { href: "/learning", label: "Learning", icon: GraduationCap },
  { href: "/mentors", label: "Find a mentor", icon: Users, permission: "mentors.request" },
  {
    href: "/sessions",
    label: "Sessions",
    icon: CalendarClock,
    permission: ["mentors.request", "mentoring.provide"],
  },
  { href: "/queue", label: "Mentor queue", icon: Inbox, permission: "tickets.work" },
  { href: "/articles", label: "Knowledge base", icon: BookText },
  { href: "/mentoring", label: "Mentoring", icon: HeartHandshake, permission: "mentoring.provide" },
  {
    href: "/assign-learning",
    label: "Assign learning",
    icon: ClipboardList,
    permission: "learning.assign",
  },
  { href: "/team", label: "My team", icon: UsersRound, permission: "team.lead" },
  { href: "/analytics", label: "My figures", icon: ChartColumn },
  { href: "/admin/users", label: "People", icon: UserCog, permission: "users.manage" },
  { href: "/admin/teams", label: "Teams", icon: Network, permission: "users.manage" },
  {
    href: "/admin/escalation",
    label: "Escalation",
    icon: Waypoints,
    permission: "escalation.manage",
  },
  {
    href: "/admin/announcements",
    label: "Announcements",
    icon: Megaphone,
    permission: "announcements.manage",
  },
  {
    href: "/admin/knowledge",
    label: "Company documents",
    icon: FileText,
    permission: "knowledge.manage",
  },
  {
    href: "/admin/learning",
    label: "Learning content",
    icon: LibraryBig,
    permission: "learning.manage",
  },
  {
    href: "/analytics/organisation",
    label: "Organisation figures",
    icon: ChartLine,
    permission: "analytics.view",
  },
  { href: "/admin/audit", label: "Audit log", icon: ScrollText, permission: "audit.view" },
  { href: "/admin/privacy", label: "Privacy", icon: ShieldCheck, permission: "privacy.manage" },
  { href: "/admin/config", label: "Configuration", icon: Settings2, permission: "audit.view" },
  { href: "/admin/ai", label: "AI health", icon: Gauge, permission: "system.view" },
  { href: "/status", label: "System status", icon: Activity, permission: "system.view" },
];

export function AppShell({ children }: { children: ReactNode }) {
  const [menuOpen, setMenuOpen] = useState(false);
  const news = useRefreshOnNotification();
  useLiveUpdates();
  const t = useT();

  return (
    <div className="lg:grid lg:min-h-dvh lg:grid-cols-[15.5rem_1fr]">
      <a
        href="#main"
        className="sr-only z-50 rounded-md bg-primary px-3 py-2 text-primary-foreground focus:not-sr-only focus:fixed focus:top-2 focus:left-2"
      >
        {t("Skip to content")}
      </a>
      {/* Here once, because the bell is on the page twice. */}
      <p role="status" aria-label="New notifications" className="sr-only">
        {news}
      </p>

      <aside className="sticky top-0 hidden h-dvh flex-col border-r bg-card lg:flex">
        <div className="flex items-center justify-between gap-2 py-4 pr-3 pl-5">
          <Logo />
          <NotificationBell />
        </div>
        <SearchBox />
        <Navigation />
        <Account />
      </aside>

      <header className="sticky top-0 z-30 flex h-14 items-center justify-between border-b bg-card px-4 lg:hidden">
        <Logo />
        <div className="flex items-center gap-1">
          <NotificationBell />
          <Sheet open={menuOpen} onOpenChange={setMenuOpen}>
            <SheetTrigger asChild>
              <Button variant="ghost" size="icon-lg" aria-label={t("Open menu")}>
                <Menu aria-hidden />
              </Button>
            </SheetTrigger>
            <SheetContent side="left" className="gap-0">
              <SheetHeader className="px-5 pt-5 pb-4">
                <SheetTitle asChild>
                  <div>
                    <Logo />
                  </div>
                </SheetTitle>
                <SheetDescription className="sr-only">{t("Main menu")}</SheetDescription>
              </SheetHeader>
              <SearchBox onSearch={() => setMenuOpen(false)} />
              <Navigation onNavigate={() => setMenuOpen(false)} />
              <Account />
            </SheetContent>
          </Sheet>
        </div>
      </header>

      <div className="min-w-0">
        <AIModeBanner />
        <main id="main" className="mx-auto w-full max-w-6xl px-4 py-6 sm:px-8 sm:py-8">
          {children}
        </main>
      </div>
    </div>
  );
}

function Navigation({ onNavigate }: { onNavigate?: () => void }) {
  const pathname = usePathname();
  const user = useCurrentUser();
  const items = NAVIGATION.filter(({ permission }) => !permission || isAllowed(user, permission));
  // The closest match only, so "/analytics/organisation" does not also mark "/analytics".
  const current = items
    .map(({ href }) => href)
    .filter((href) => (href === "/" ? pathname === "/" : pathname.startsWith(href)))
    .sort((a, b) => b.length - a.length)[0];

  return (
    <nav aria-label="Main" className="flex-1 overflow-y-auto px-3">
      <ul className="space-y-0.5">
        {items.map(({ href, label, icon: Icon }) => {
          const active = href === current;
          return (
            <li key={href}>
              <Link
                href={href}
                onClick={onNavigate}
                aria-current={active ? "page" : undefined}
                className={cn(
                  "flex items-center gap-2.5 rounded-lg px-2.5 py-2 text-sm font-medium outline-none focus-visible:ring-3 focus-visible:ring-ring/50",
                  active
                    ? "bg-accent text-accent-foreground"
                    : "text-muted-foreground hover:bg-muted hover:text-foreground",
                )}
              >
                <Icon aria-hidden className="size-4" />
                <T>{label}</T>
              </Link>
            </li>
          );
        })}
      </ul>
    </nav>
  );
}

function Account() {
  const user = useCurrentUser();
  const logout = useMutation({
    mutationFn: () =>
      api("/auth/logout", { method: "POST" }).catch((error) => {
        // When the session has already ended, the user is signed out, which is what they want.
        if (!isSignedOut(error)) throw error;
      }),
    onSuccess: () => {
      announceUser(null);
      // A full page load removes everything this user had open from memory.
      // eslint-disable-next-line @next/next/no-location-assign-relative-destination
      window.location.assign("/login");
    },
  });

  return (
    <div className="border-t p-4">
      <Link
        href="/profile"
        className="-mx-2 flex items-center gap-3 rounded-lg px-2 py-1 outline-none hover:bg-muted/60 focus-visible:ring-3 focus-visible:ring-ring/50"
      >
        <Avatar user={user} />
        <span className="min-w-0">
          <span className="block truncate text-sm font-medium">{user.name}</span>
          <span className="block text-xs text-muted-foreground">
            {roleNames(user.roles)} · <T>Your profile</T>
          </span>
        </span>
      </Link>
      {user.is_demo && (
        <p className="mt-1 text-xs text-muted-foreground">
          <T>Demo account with fictional data</T>
        </p>
      )}
      <Button
        variant="outline"
        size="sm"
        className="mt-3 w-full"
        disabled={logout.isPending || logout.isSuccess}
        onClick={() => logout.mutate()}
      >
        <LogOut aria-hidden /> <T>Sign out</T>
      </Button>
    </div>
  );
}

export type AIStatus = { mode: AIMode; max_question_chars?: number };

export function useAIStatus(): AIStatus | undefined {
  const status = useQuery({
    queryKey: ["ai-status"],
    queryFn: () => api<AIStatus>("/ai/status"),
    staleTime: 60_000,
  });
  return status.data;
}

export function useAIMode(): AIMode | undefined {
  return useAIStatus()?.mode;
}

const MODE_TEXT = {
  simulated: {
    icon: FlaskConical,
    text: "Test mode: answers are simulated by a simple program, not by an AI model.",
  },
  not_configured: {
    icon: PlugZap,
    text: "Limited mode: no AI model is connected yet. You can still ask a senior employee.",
  },
};

function AIModeBanner() {
  const mode = useAIMode();
  if (!mode || mode === "live") return null;
  const { icon: Icon, text } = MODE_TEXT[mode];
  return (
    <p
      role="status"
      className="flex items-center justify-center gap-2 border-b bg-warning-soft px-4 py-2 text-center text-sm font-medium text-warning"
    >
      <Icon aria-hidden className="size-4 shrink-0" />
      <T>{text}</T>
    </p>
  );
}
