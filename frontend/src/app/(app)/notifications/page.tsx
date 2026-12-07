import type { Metadata } from "next";
import { redirect } from "next/navigation";

import { PageIntro } from "@/components/layout/page-intro";
import { NotificationsList } from "@/features/notifications/notifications-list";
import { getServerMe } from "@/lib/api/server";

export const metadata: Metadata = { title: "Notifications" };

export default async function NotificationsPage() {
  // The proxy already requires sign-in; this server check covers direct renders and expired sessions.
  const me = await getServerMe();
  if (!me) redirect("/login?next=/notifications");
  return (
    <>
      <PageIntro
        crumbs={[{ label: "AURELOT", href: "/" }, { label: "Notifications" }]}
        title="Notifications"
        description="Updates about auctions you follow and take part in. Only you can see your notifications."
      />
      <NotificationsList />
    </>
  );
}
