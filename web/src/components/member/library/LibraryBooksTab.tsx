import { LibraryBookCategory } from "../../../types/bibliotheque";
import { LIBRARY_BOOK_CATEGORY_OPTIONS } from "../../../utils/libraryUtils";
import Dropdown from "../../Dropdown";
import { LibraryBooksTabProps } from "./bookForm";
import LibraryBookCard from "./LibraryBookCard";
import LibraryBookRequestsPanel from "./LibraryBookRequestsPanel";
import LibraryEditBookForm from "./LibraryEditBookForm";
import LibraryNewBookForm from "./LibraryNewBookForm";

const LibraryBooksTab = ({
  books,
  myBooks,
  loadingBooks,
  loadingMyBooks,
  isAdmin,
  currentUserId,
  bookSearch,
  bookCategory,
  showOnlyAvailable,
  showBookCreateForm,
  showBookEditForm,
  selectedRequestsBookId,
  selectedBookRequests,
  loadingBookRequests,
  newBookForm,
  editBookForm,
  dueDaysByRequest,
  statusColorMap,
  getStatusLabel,
  formatDate,
  getOfferCountdown,
  onBookSearchChange,
  onBookCategoryChange,
  onToggleOnlyAvailable,
  onToggleCreateForm,
  onNewBookFieldChange,
  onEditBookFieldChange,
  onCreateBook,
  onOpenEditBook,
  onUpdateBook,
  onCancelEditBook,
  onToggleBookRequests,
  onToggleBookAvailability,
  onDeleteBook,
  onAcceptRequest,
  onCancelRequest,
  onExpireRequest,
  onDueDaysChange,
  onCreateLoan,
}: LibraryBooksTabProps) => {
  return (
    <section className="space-y-6">
      <div className="bg-white rounded-2xl shadow-lg p-4 sm:p-6 border border-gray-100">
        <div className="flex flex-col lg:flex-row gap-3 lg:items-center lg:justify-between mb-4">
          <h2 className="text-lg font-semibold text-gray-900">Catalogue</h2>
          <div className="flex items-center gap-2">
            <button
              onClick={onToggleOnlyAvailable}
              className={`px-3 py-2 rounded-lg text-sm ${
                showOnlyAvailable ? "bg-green-100 text-green-700" : "bg-gray-100 text-gray-700"
              }`}
            >
              Disponibles uniquement
            </button>
            <button
              onClick={onToggleCreateForm}
              className="px-3 py-2 rounded-lg text-sm bg-gradient-to-r from-primary to-red-500 text-white"
            >
              <i className="fa-solid fa-plus mr-2"></i>
              Ajouter un livre
            </button>
          </div>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 gap-3 mb-4">
          <input
            value={bookSearch ?? ""}
            onChange={(e) => onBookSearchChange(e.target.value)}
            placeholder="Rechercher par titre ou auteur"
            className="px-3 py-2 border border-gray-300 rounded-xl text-sm"
          />
          <Dropdown
            value={bookCategory ?? ""}
            onChange={(e) => onBookCategoryChange(e.target.value as LibraryBookCategory | "")}
            options={[{ value: "", label: "Toutes les catégories" }, ...LIBRARY_BOOK_CATEGORY_OPTIONS]}
            className="py-2 text-sm"
          />
        </div>

        {showBookCreateForm && (
          <LibraryNewBookForm
            newBookForm={newBookForm}
            onNewBookFieldChange={onNewBookFieldChange}
            onCreateBook={onCreateBook}
          />
        )}

        {showBookEditForm && (
          <LibraryEditBookForm
            editBookForm={editBookForm}
            onEditBookFieldChange={onEditBookFieldChange}
            onUpdateBook={onUpdateBook}
            onCancelEditBook={onCancelEditBook}
          />
        )}

        {loadingBooks ? (
          <div className="flex justify-center py-12">
            <i className="fa-solid fa-spinner fa-spin text-2xl text-primary"></i>
          </div>
        ) : books.length === 0 ? (
          <div className="py-10 px-4 rounded-2xl border border-dashed border-gray-300 bg-gradient-to-br from-gray-50 to-white text-center">
            <div className="w-14 h-14 mx-auto rounded-2xl bg-primary/10 text-primary flex items-center justify-center mb-3">
              <i className="fa-solid fa-book-open text-xl"></i>
            </div>
            <h3 className="text-base font-semibold text-gray-900">Aucun livre trouvé</h3>
            <p className="text-sm text-gray-500 mt-1">
              Essayez d&apos;élargir vos filtres ou publiez une nouvelle annonce.
            </p>
            <button
              type="button"
              onClick={onToggleCreateForm}
              className="mt-4 px-4 py-2 rounded-lg text-sm bg-gradient-to-r from-primary to-red-500 text-white"
            >
              Ajouter un livre
            </button>
          </div>
        ) : (
          <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-3 2xl:grid-cols-4 gap-4">
            {books.map((book) => (
              <LibraryBookCard
                key={`catalog-${book.id}`}
                book={book}
                mode="catalog"
                onOpenEditBook={onOpenEditBook}
                onToggleBookRequests={onToggleBookRequests}
                onToggleBookAvailability={onToggleBookAvailability}
                onDeleteBook={onDeleteBook}
              />
            ))}
          </div>
        )}
      </div>

      <div className="bg-white rounded-2xl shadow-lg p-4 sm:p-6 border border-gray-100">
        <h2 className="text-lg font-semibold text-gray-900 mb-3">Mes livres</h2>
        {loadingMyBooks ? (
          <div className="flex justify-center py-12">
            <i className="fa-solid fa-spinner fa-spin text-2xl text-primary"></i>
          </div>
        ) : myBooks.length === 0 ? (
          <div className="py-8 px-4 rounded-2xl border border-dashed border-gray-300 bg-gray-50 text-center">
            <div className="w-12 h-12 mx-auto rounded-xl bg-blue-100 text-blue-700 flex items-center justify-center mb-3">
              <i className="fa-solid fa-plus"></i>
            </div>
            <h3 className="text-sm font-semibold text-gray-900">Aucun livre publié</h3>
            <p className="text-sm text-gray-500 mt-1">Ajoutez votre premier livre pour commencer les prêts.</p>
            <button
              type="button"
              onClick={onToggleCreateForm}
              className="mt-3 px-3 py-1.5 rounded-lg text-xs bg-blue-100 text-blue-700"
            >
              Publier un livre
            </button>
          </div>
        ) : (
          <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-3 2xl:grid-cols-4 gap-4">
            {myBooks.map((book) => (
              <LibraryBookCard
                key={`mine-${book.id}`}
                book={book}
                mode="mine"
                onOpenEditBook={onOpenEditBook}
                onToggleBookRequests={onToggleBookRequests}
                onToggleBookAvailability={onToggleBookAvailability}
                onDeleteBook={onDeleteBook}
              />
            ))}
          </div>
        )}

        {selectedRequestsBookId && (
          <LibraryBookRequestsPanel
            isAdmin={isAdmin}
            currentUserId={currentUserId}
            selectedBookRequests={selectedBookRequests}
            loadingBookRequests={loadingBookRequests}
            dueDaysByRequest={dueDaysByRequest}
            statusColorMap={statusColorMap}
            getStatusLabel={getStatusLabel}
            formatDate={formatDate}
            getOfferCountdown={getOfferCountdown}
            onAcceptRequest={onAcceptRequest}
            onCancelRequest={onCancelRequest}
            onExpireRequest={onExpireRequest}
            onDueDaysChange={onDueDaysChange}
            onCreateLoan={onCreateLoan}
          />
        )}
      </div>
    </section>
  );
};

export default LibraryBooksTab;
