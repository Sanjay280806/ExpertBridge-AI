import { AppShell } from "@/components/app-shell";
import { SessionProvider } from "@/features/auth/session";

/** Everything in this folder needs a signed-in user. */
export default function SignedInLayout({ children }: LayoutProps<"/">) {
  return (
    <SessionProvider>
      <AppShell>{children}</AppShell>
    </SessionProvider>
  );
}
