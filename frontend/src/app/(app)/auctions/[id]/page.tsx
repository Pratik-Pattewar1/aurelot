import { AuctionDetail } from "@/features/auctions/components/auction-detail";

export default async function AuctionPage(props: PageProps<"/auctions/[id]">) {
  const { id } = await props.params;
  return <AuctionDetail id={id} />;
}
