import { AppHeader } from "@/components/app-header";
import { RealtimeBridge } from "@/features/realtime/realtime-bridge";

export default function AppLayout({ children }: { children: React.ReactNode }) {
  return (
    <>
      <AppHeader />
      <RealtimeBridge />
      <main className="mx-auto w-full max-w-6xl flex-1 px-4 py-10 sm:px-6">{children}</main>
    </>
  );
}
