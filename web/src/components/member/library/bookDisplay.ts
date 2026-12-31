// Display helpers of a library book (EM-087).
export const getBookImageUrl = (imageUrl?: string | null) => {
  if (!imageUrl) return "/logo.png";
  if (imageUrl.startsWith("http://") || imageUrl.startsWith("https://")) return imageUrl;
  const backend = import.meta.env.VITE_BACKEND_URL || "";
  const normalized = imageUrl.startsWith("./") ? imageUrl.slice(1) : imageUrl;
  return `${backend}${normalized.startsWith("/") ? normalized : `/${normalized}`}`;
};

export const truncateDescription = (value?: string | null) => {
  if (!value) return "";
  return value.length > 50 ? `${value.slice(0, 50)}...` : value;
};

export const getMemberDisplayName = (member?: {
  name?: string;
  firstName?: string;
  lastName?: string;
  email?: string;
}) => {
  return member?.name || `${member?.firstName || ""} ${member?.lastName || ""}`.trim() || member?.email || "Membre";
};
