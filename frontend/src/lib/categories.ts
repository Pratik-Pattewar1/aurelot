/**
 * The 17 canonical marketplace categories. Must match backend/app/schemas/auction.py
 * (`Category`), which validates `?category=` and serves GET /auctions/categories.
 * Shared by the marketplace filter and the admin auction form.
 */
export const CATEGORIES = [
  "Antiques", "Art", "Books", "Cameras", "Collectibles", "Electronics", "Fashion", "Furniture", "Handcrafted",
  "Home Decor", "Jewellery", "Musical Instruments", "Sports", "Tech Accessories", "Textiles", "Vintage", "Watches",
] as const;

export type Category = (typeof CATEGORIES)[number];

export const isCategory = (value: string | null | undefined): value is Category =>
  value != null && (CATEGORIES as readonly string[]).includes(value);
