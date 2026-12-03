/** Mirrors backend/app/schemas. Money values are integers in minor units (paise). */

export type Role = "bidder" | "admin" | "owner";

/** Owners hold every administrator capability. */
export const isAdminRole = (role: Role | undefined | null) => role === "admin" || role === "owner";

export type AuctionStatus = "draft" | "scheduled" | "live" | "closing" | "closed" | "cancelled";

export interface UserProfile {
  id: string;
  email: string | null;
  full_name: string;
  role: Role;
  created_at: string;
}

export interface AuctionImage {
  id: string;
  url: string;
  alt_text: string;
  is_primary: boolean;
  sort_order: number;
  width: number | null;
  height: number | null;
}

export interface AuctionPublic {
  id: string;
  title: string;
  description: string;
  category: string;
  item_condition: string | null;
  starting_price: number;
  currency: string;
  start_time: string;
  end_time: string;
  status: AuctionStatus;
  bid_count: number | null;
  primary_image_url: string | null;
  image_urls?: string[];
  created_at: string;
}

export interface AuctionPublicDetail extends AuctionPublic {
  images: AuctionImage[];
}

export interface AuctionAdmin extends AuctionPublic {
  reserve_price: number | null;
  /** Demonstration catalogue listing (admin-only flag). */
  is_demo?: boolean;
  show_bid_count: boolean;
  created_by: string;
  updated_at: string;
  version: number;
  bid_count: number;
}

export interface AuctionAdminDetail extends AuctionAdmin {
  cancel_reason: string | null;
  images: AuctionImage[];
}

/** Editable fields (create + update). Money in minor units, times as ISO strings with offset. */
export interface AuctionInput {
  title: string;
  description: string;
  category: string;
  item_condition: string | null;
  starting_price: number;
  reserve_price: number | null;
  start_time: string;
  end_time: string;
  show_bid_count: boolean;
}

export interface Page<T> {
  items: T[];
  total: number;
  limit: number;
  offset: number;
}

export interface ApiErrorBody {
  error: { code: string; message: string; details?: unknown };
}
