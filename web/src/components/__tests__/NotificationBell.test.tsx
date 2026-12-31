// COM-013: the bell of the Espace Membre.
import { fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import NotificationBell from "../NotificationBell";
import { NotificationList } from "../../types/notification";

const markRead = vi.fn();
const markAllRead = vi.fn();
const state: { data: NotificationList } = { data: { items: [], unreadCount: 0 } };

vi.mock("../../services/hooks/useNotifications", () => ({
  useNotifications: () => ({ data: state.data }),
  useMarkNotificationRead: () => ({ mutate: markRead, isPending: false }),
  useMarkAllNotificationsRead: () => ({ mutate: markAllRead, isPending: false }),
}));

const notification = (id: string, title: string, createdAt: string, readAt: string | null, link: string | null) => ({
  id,
  domain: "commissions",
  type: "essai",
  title,
  body: null,
  link,
  readAt,
  createdAt,
});

const show = () =>
  render(
    <MemoryRouter initialEntries={["/"]}>
      <Routes>
        <Route path="/" element={<NotificationBell />} />
        <Route path="/association/commissions/:id" element={<p>Page de la commission</p>} />
      </Routes>
    </MemoryRouter>,
  );

describe("NotificationBell", () => {
  beforeEach(() => {
    markRead.mockReset();
    markAllRead.mockReset();
    state.data = {
      items: [
        notification(
          "n2",
          "Candidature en attente",
          "2026-12-31T10:00:00.123456Z",
          null,
          "/association/commissions/c1?candidature=a1",
        ),
        notification("n1", "Séance annulée", "2026-12-30T10:00:00Z", "2026-12-30T11:00:00Z", null),
      ],
      unreadCount: 1,
    };
  });

  it("shows the unread count and the unread notifications in bold", () => {
    show();
    fireEvent.click(screen.getByRole("button", { name: "Notifications, 1 non lues" }));
    expect(screen.getByText("Candidature en attente")).toHaveClass("font-semibold");
    expect(screen.getByText("Séance annulée")).not.toHaveClass("font-semibold");
  });

  it("opens the page of a notification and marks it as read", () => {
    show();
    fireEvent.click(screen.getByRole("button", { name: "Notifications, 1 non lues" }));
    fireEvent.click(screen.getByText("Candidature en attente"));
    expect(markRead).toHaveBeenCalledWith("n2");
    expect(screen.getByText("Page de la commission")).toBeInTheDocument();
  });

  it("does not mark again a notification already read", () => {
    show();
    fireEvent.click(screen.getByRole("button", { name: "Notifications, 1 non lues" }));
    fireEvent.click(screen.getByText("Séance annulée"));
    expect(markRead).not.toHaveBeenCalled();
  });

  it("marks as read up to the newest notification shown", () => {
    show();
    fireEvent.click(screen.getByRole("button", { name: "Notifications, 1 non lues" }));
    fireEvent.click(screen.getByRole("button", { name: "Tout marquer comme lu" }));
    expect(markAllRead).toHaveBeenCalledWith("2026-12-31T10:00:00.123456Z");
  });

  it("says when there is nothing", () => {
    state.data = { items: [], unreadCount: 0 };
    show();
    fireEvent.click(screen.getByRole("button", { name: "Notifications" }));
    expect(screen.getByText("Aucune notification")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Tout marquer comme lu" })).not.toBeInTheDocument();
  });
});
