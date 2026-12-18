import { AppShell } from "@/components/app-shell";
import { SessionProvider } from "@/features/auth/session";
import { OnboardingGate } from "@/features/onboarding/onboarding-gate";

/** Everything in this folder needs a signed-in user, who has seen the welcome steps once. */
export default function SignedInLayout({ children }: LayoutProps<"/">) {
  return (
    <SessionProvider>
      <AppShell>
        <OnboardingGate>{children}</OnboardingGate>
      </AppShell>
    </SessionProvider>
  );
}
