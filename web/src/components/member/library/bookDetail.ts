// Helpers of the page of a library book (EM-087).
import { LibraryBookCategory } from "../../../types/bibliotheque";

export const statusColorMap: Record<string, string> = {
  available: "bg-green-100 text-green-700 border border-green-200",
  loaned: "bg-amber-100 text-amber-700 border border-amber-200",
  paused: "bg-gray-200 text-gray-700 border border-gray-300",
  queued: "bg-blue-100 text-blue-700 border border-blue-200",
  offered: "bg-emerald-100 text-emerald-700 border border-emerald-200",
  accepted: "bg-indigo-100 text-indigo-700 border border-indigo-200",
  expired: "bg-gray-200 text-gray-700 border border-gray-300",
  cancelled: "bg-red-100 text-red-700 border border-red-200",
  fulfilled: "bg-purple-100 text-purple-700 border border-purple-200",
};

export const formatDateTime = (value?: string | null) => {
  if (!value) return "Non défini";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  return date.toLocaleString("fr-FR", {
    day: "2-digit",
    month: "short",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
};

export const getOfferCountdown = (offerExpiresAt?: string | null) => {
  if (!offerExpiresAt) return null;
  const diff = new Date(offerExpiresAt).getTime() - Date.now();
  if (diff <= 0) return "Expiré";
  const hours = Math.floor(diff / (1000 * 60 * 60));
  const minutes = Math.floor((diff % (1000 * 60 * 60)) / (1000 * 60));
  return `Expire dans ${hours}h ${minutes}m`;
};

export const getBookImageUrl = (imageUrl?: string | null) => {
  if (!imageUrl) return "/logo.png";
  if (imageUrl.startsWith("http://") || imageUrl.startsWith("https://")) return imageUrl;
  const backend = import.meta.env.VITE_BACKEND_URL || "";
  const normalized = imageUrl.startsWith("./") ? imageUrl.slice(1) : imageUrl;
  return `${backend}${normalized.startsWith("/") ? normalized : `/${normalized}`}`;
};

export const getMemberDisplayName = (member?: {
  name?: string;
  firstName?: string;
  lastName?: string;
  email?: string;
}) => {
  return member?.name || `${member?.firstName || ""} ${member?.lastName || ""}`.trim() || member?.email || "Membre";
};

export const getAvailabilityModeLabel = (mode?: string | null) => {
  if (!mode) return null;
  const labels: Record<string, string> = {
    always: "Toujours disponible",
    from_date: "Disponible à partir d’une date",
    paused: "En pause",
  };
  return labels[mode] || mode;
};

export interface EditBookFormState {
  title: string;
  author: string;
  category: LibraryBookCategory | "";
  description: string;
  language: string;
  defaultLoanDays: number;
  pageCount: number | "";
  image: File | null;
}
