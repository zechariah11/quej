import { BookOpen, Camera, Coffee, Disc3, Martini, Palette, Sparkles, UtensilsCrossed } from "lucide-react";
import type { Lane } from "../types";

export function LaneIcon({ lane, category, size = 22 }: { lane: Lane; category?: string | null; size?: number }) {
  const props = { size, "aria-hidden": true as const };
  switch (lane) {
    case "music":
      return <Disc3 {...props} />;
    case "art":
      return <Palette {...props} />;
    case "photo":
      return <Camera {...props} />;
    case "food":
      if (category === "cafe") return <Coffee {...props} />;
      if (category === "bookstore") return <BookOpen {...props} />;
      if (category === "restaurant") return <UtensilsCrossed {...props} />;
      return <Martini {...props} />;
    default:
      return <Sparkles {...props} />;
  }
}
