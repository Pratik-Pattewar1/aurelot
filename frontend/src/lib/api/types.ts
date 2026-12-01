/** Mirrors backend/app/schemas. Money values are integers in minor units (paise). */

export type Role = "bidder" | "admin";

export type AuctionStatus = "draft" | "scheduled" | "live" | "closing" | "closed" | "cancelled";

export interface UserProfile {
  id: string;
  email: string | null;
  full_name: string;
  role: Role;
  created_at: string;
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
  created_at: string;
}

export interface AuctionAdmin extends AuctionPublic {
  reserve_price: number | null;
  show_bid_count: boolean;
  created_by: string;
  updated_at: string;
  bid_count: number;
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
