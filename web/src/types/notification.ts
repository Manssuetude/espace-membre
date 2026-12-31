// COM-013: the bell of the Espace Membre.
export interface AppNotification {
  id: string;
  domain: string;
  type: string;
  title: string;
  body: string | null;
  // A page of the EM, or null when there is none to open
  link: string | null;
  readAt: string | null;
  createdAt: string;
}

export interface NotificationList {
  items: AppNotification[];
  unreadCount: number;
}
