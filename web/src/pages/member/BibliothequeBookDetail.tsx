import { useMemo, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { useAuth } from "../../contexts/AuthContext";
import {
  useAcceptLibraryRequest,
  useCancelLibraryRequest,
  useCreateLibraryLoan,
  useDeleteLibraryBook,
  useExpireLibraryRequest,
  useLibraryBook,
  useLibraryBookRequests,
  useRequestLibraryBook,
  useUpdateLibraryBook,
  useUpdateLibraryBookAvailability,
} from "../../services/hooks/useLibrary";
import { LibraryBookRequest } from "../../types/bibliotheque";
import { getLibraryCategoryLabel, getLibraryStatusLabel } from "../../utils/libraryUtils";

import {
  EditBookFormState,
  formatDateTime,
  getAvailabilityModeLabel,
  getBookImageUrl,
  getMemberDisplayName,
  statusColorMap,
} from "../../components/member/library/bookDetail";
import BookDetailEditForm from "../../components/member/library/BookDetailEditForm";
import BookDetailRequests from "../../components/member/library/BookDetailRequests";

const BibliothequeBookDetail = () => {
  const { id = "" } = useParams();
  const navigate = useNavigate();
  const { user } = useAuth();
  const [dueDaysByRequest, setDueDaysByRequest] = useState<Record<string, number>>({});
  const [showEditForm, setShowEditForm] = useState(false);
  const [editBookForm, setEditBookForm] = useState<EditBookFormState>({
    title: "",
    author: "",
    category: "",
    description: "",
    language: "FR",
    defaultLoanDays: 21,
    pageCount: "",
    image: null,
  });

  const isAdmin = user?.role === "admin" || user?.role === "super_admin";

  const { data: book, isLoading: loadingBook } = useLibraryBook(id);
  const isOwner = book?.ownerId === user?.id;

  const { data: requests, isLoading: loadingRequests } = useLibraryBookRequests(id, Boolean(isOwner));

  const requestBookMutation = useRequestLibraryBook();
  const acceptRequestMutation = useAcceptLibraryRequest();
  const cancelRequestMutation = useCancelLibraryRequest();
  const expireRequestMutation = useExpireLibraryRequest();
  const createLoanMutation = useCreateLibraryLoan();
  const updateBookAvailabilityMutation = useUpdateLibraryBookAvailability();
  const updateBookMutation = useUpdateLibraryBook();
  const deleteBookMutation = useDeleteLibraryBook();

  const sortedRequests = useMemo(() => {
    return [...(requests || [])].sort(
      (a: LibraryBookRequest, b: LibraryBookRequest) =>
        new Date(a.createdAt).getTime() - new Date(b.createdAt).getTime(),
    );
  }, [requests]);

  const myRequests = useMemo(() => {
    if (!user?.id) return [] as LibraryBookRequest[];
    return sortedRequests.filter((request) => (request.borrowerId || request.requesterId) === user.id);
  }, [sortedRequests, user?.id]);

  const visibleRequests = isOwner ? sortedRequests : myRequests;

  if (loadingBook) {
    return (
      <div className="flex items-center justify-center min-h-[300px]">
        <i className="fa-solid fa-spinner fa-spin text-2xl text-primary"></i>
      </div>
    );
  }

  if (!book) {
    return (
      <div className="bg-white rounded-2xl p-6 border border-gray-200">
        <p className="text-gray-700">Livre introuvable.</p>
        <Link to="/association/bibliotheque" className="text-primary text-sm mt-3 inline-block">
          Retour à la bibliothèque
        </Link>
      </div>
    );
  }

  const ownerDisplayName = getMemberDisplayName(book.owner);
  const availabilityModeLabel = getAvailabilityModeLabel(book.availabilityMode);
  const shouldShowAvailabilityMode = Boolean(availabilityModeLabel);
  const shouldShowCondition = Boolean(book.condition);
  const shouldShowAvailableFrom = Boolean(book.availableFrom);

  const handleOpenEditForm = () => {
    setEditBookForm({
      title: book.title || "",
      author: book.author || "",
      category: book.category || "",
      description: book.description || "",
      language: book.language || "FR",
      defaultLoanDays: book.defaultLoanDays || 21,
      pageCount: book.pageCount ?? "",
      image: null,
    });
    setShowEditForm(true);
  };

  const handleUpdateBook = () => {
    if (!editBookForm.title.trim() || !editBookForm.author.trim()) return;
    updateBookMutation.mutate(
      {
        bookId: book.id,
        data: {
          title: editBookForm.title.trim(),
          author: editBookForm.author.trim(),
          category: editBookForm.category || undefined,
          description: editBookForm.description.trim() || undefined,
          language: editBookForm.language.trim() || undefined,
          defaultLoanDays: editBookForm.defaultLoanDays,
          pageCount: editBookForm.pageCount === "" ? undefined : Number(editBookForm.pageCount),
          image: editBookForm.image || undefined,
        },
      },
      {
        onSuccess: () => setShowEditForm(false),
      },
    );
  };

  const handleDeleteBook = () => {
    if (!window.confirm("Supprimer ce livre ? Cette action est définitive.")) return;
    deleteBookMutation.mutate(book.id, {
      onSuccess: () => navigate("/association/bibliotheque"),
    });
  };

  return (
    <div className="space-y-6">
      <Link to="/association/bibliotheque" className="inline-flex items-center text-sm text-primary hover:underline">
        <i className="fa-solid fa-arrow-left mr-2"></i>
        Retour à la bibliothèque
      </Link>

      <section className="rounded-2xl border border-gray-200 bg-white shadow-sm p-4 sm:p-6">
        <div className="grid grid-cols-1 xl:grid-cols-[260px,minmax(0,1fr)] gap-4 items-start">
          <aside className="space-y-3">
            <div className="relative rounded-2xl overflow-hidden border border-gray-200 shadow-sm aspect-[3/4] bg-slate-100">
              <img src={getBookImageUrl(book.imageUrl)} alt={book.title} className="w-full h-full object-cover" />
              <div className="absolute inset-0 bg-gradient-to-t from-black/60 via-black/10 to-transparent"></div>
              <div className="absolute bottom-3 left-3 right-3">
                <h1 className="text-lg font-bold text-white line-clamp-2 drop-shadow">{book.title}</h1>
                <p className="text-xs text-white/90 line-clamp-1">{book.author}</p>
              </div>
            </div>

            <div className="p-4 rounded-xl border border-gray-200 bg-gray-50 text-xs text-gray-500">
              <p>Ajouté le {formatDateTime(book.createdAt)}</p>
              <p className="mt-1">Mis à jour le {formatDateTime(book.updatedAt)}</p>
            </div>
          </aside>

          <div className="space-y-4">
            <div className="rounded-xl border border-gray-200 bg-white p-4">
              <div className="flex flex-col lg:flex-row lg:items-start lg:justify-between gap-3">
                <div className="min-w-0">
                  <h2 className="text-2xl font-bold text-gray-900 leading-tight">{book.title}</h2>
                  <p className="text-base text-gray-600 mt-1">{book.author}</p>
                  <p className="text-sm text-gray-500 mt-2">
                    Propriétaire: <span className="font-medium text-gray-700">{ownerDisplayName}</span>
                  </p>
                </div>

                <div className="flex flex-wrap gap-2 lg:justify-end">
                  {book.status !== "available" && (
                    <span
                      className={`px-2.5 py-1 rounded-full text-xs font-semibold ${statusColorMap[book.status] || "bg-gray-100 text-gray-700"}`}
                    >
                      {getLibraryStatusLabel(book.status)}
                    </span>
                  )}
                  <span className="px-2.5 py-1 rounded-full text-xs font-semibold bg-gray-100 text-gray-700 border border-gray-200">
                    {getLibraryCategoryLabel(book.category)}
                  </span>
                  {book.isAvailableNow && (
                    <span className="px-2.5 py-1 rounded-full text-xs font-semibold bg-green-100 text-green-700 border border-green-200">
                      Disponible maintenant
                    </span>
                  )}
                </div>
              </div>

              <div className="mt-4 flex flex-wrap gap-2">
                {!isOwner && (
                  <button
                    onClick={() => requestBookMutation.mutate(book.id)}
                    disabled={requestBookMutation.isPending}
                    className="px-4 py-2 rounded-lg text-sm bg-gradient-to-r from-accent to-blue-600 text-white disabled:opacity-60"
                  >
                    <i className="fa-solid fa-hand mr-2"></i>
                    {book.isAvailableNow ? "Demander ce livre" : "S'inscrire en liste d'attente"}
                  </button>
                )}

                {isOwner && (
                  <>
                    <button
                      onClick={() =>
                        updateBookAvailabilityMutation.mutate({
                          bookId: book.id,
                          data: {
                            availabilityMode: book.availabilityMode === "paused" ? "always" : "paused",
                            availableFrom: null,
                            status: book.availabilityMode === "paused" ? "available" : "paused",
                          },
                        })
                      }
                      className="px-4 py-2 rounded-lg text-sm bg-gray-100 text-gray-700"
                    >
                      <i className={`fa-solid ${book.availabilityMode === "paused" ? "fa-play" : "fa-pause"} mr-2`}></i>
                      {book.availabilityMode === "paused" ? "Reprendre" : "Mettre en pause"}
                    </button>
                    <button
                      onClick={handleOpenEditForm}
                      className="px-4 py-2 rounded-lg text-sm bg-blue-100 text-blue-700"
                    >
                      <i className="fa-solid fa-pen mr-2"></i>
                      Modifier
                    </button>
                    <button onClick={handleDeleteBook} className="px-4 py-2 rounded-lg text-sm bg-red-100 text-red-700">
                      <i className="fa-solid fa-trash mr-2"></i>
                      Supprimer
                    </button>
                  </>
                )}
              </div>
            </div>

            <div className="bg-gray-50 border border-gray-200 rounded-xl p-4">
              <h2 className="font-semibold text-gray-900 mb-2">À propos du livre</h2>
              <p className="text-sm text-gray-700 whitespace-pre-wrap">
                {book.description || "Aucune description fournie."}
              </p>
              {book.comment && <p className="text-sm text-gray-600 mt-3 italic">Note: {book.comment}</p>}
            </div>

            {showEditForm && isOwner && (
              <BookDetailEditForm
                editBookForm={editBookForm}
                setEditBookForm={setEditBookForm}
                setShowEditForm={setShowEditForm}
                handleUpdateBook={handleUpdateBook}
                updateBookMutation={updateBookMutation}
              />
            )}

            <div className="grid grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 gap-3">
              <div className="p-3 rounded-xl border border-gray-200 bg-white">
                <p className="text-xs text-gray-500">Langue</p>
                <p className="text-sm font-medium text-gray-900 mt-1">{book.language || "N/A"}</p>
              </div>
              <div className="p-3 rounded-xl border border-gray-200 bg-white">
                <p className="text-xs text-gray-500">Pages</p>
                <p className="text-sm font-medium text-gray-900 mt-1">{book.pageCount || "N/A"}</p>
              </div>
              <div className="p-3 rounded-xl border border-gray-200 bg-white">
                <p className="text-xs text-gray-500">Durée de prêt</p>
                <p className="text-sm font-medium text-gray-900 mt-1">{book.defaultLoanDays || 21} jours</p>
              </div>
              {shouldShowAvailabilityMode && (
                <div className="p-3 rounded-xl border border-gray-200 bg-white">
                  <p className="text-xs text-gray-500">Disponibilité</p>
                  <p className="text-sm font-medium text-gray-900 mt-1">{availabilityModeLabel}</p>
                </div>
              )}
              {shouldShowCondition && (
                <div className="p-3 rounded-xl border border-gray-200 bg-white">
                  <p className="text-xs text-gray-500">Condition</p>
                  <p className="text-sm font-medium text-gray-900 mt-1">{book.condition}</p>
                </div>
              )}
              {shouldShowAvailableFrom && (
                <div className="p-3 rounded-xl border border-gray-200 bg-white">
                  <p className="text-xs text-gray-500">Disponible à partir de</p>
                  <p className="text-sm font-medium text-gray-900 mt-1">{formatDateTime(book.availableFrom)}</p>
                </div>
              )}
            </div>
          </div>
        </div>
      </section>

      {isOwner && (
        <section className="bg-white rounded-2xl p-6 border border-gray-200 shadow-sm">
          <h2 className="text-lg font-semibold text-gray-900 mb-4">File des demandes</h2>

          {loadingRequests ? (
            <div className="flex justify-center py-8">
              <i className="fa-solid fa-spinner fa-spin text-primary"></i>
            </div>
          ) : visibleRequests.length === 0 ? (
            <p className="text-sm text-gray-500">Aucune demande pour ce livre.</p>
          ) : (
            <BookDetailRequests
              user={user}
              isAdmin={isAdmin}
              isOwner={isOwner}
              book={book}
              dueDaysByRequest={dueDaysByRequest}
              setDueDaysByRequest={setDueDaysByRequest}
              visibleRequests={visibleRequests}
              acceptRequestMutation={acceptRequestMutation}
              cancelRequestMutation={cancelRequestMutation}
              expireRequestMutation={expireRequestMutation}
              createLoanMutation={createLoanMutation}
            />
          )}
        </section>
      )}
    </div>
  );
};

export default BibliothequeBookDetail;
