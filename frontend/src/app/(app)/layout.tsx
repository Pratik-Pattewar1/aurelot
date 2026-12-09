import { AppHeader } from "@/components/app-header";
import { FooterGate } from "@/components/layout/footer-gate";
import { SiteFooter } from "@/components/layout/site-footer";
import { RealtimeBridge } from "@/features/realtime/realtime-bridge";

export default function AppLayout({ children }: { children: React.ReactNode }) {
  return (
    <>
      <AppHeader />
      <RealtimeBridge />
      {/* Pages own their full-width bands (PageIntro) and containers (PageBody). */}
      <main className="flex w-full flex-1 flex-col">{children}</main>
      {/* Full footer: Marketplace only here (the landing page renders its own). */}
      <FooterGate><SiteFooter /></FooterGate>
    </>
  );
}
