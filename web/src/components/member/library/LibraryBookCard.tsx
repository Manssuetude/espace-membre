// Card of a book in the catalog or in « Mes livres ». Part of LibraryBooksTab (EM-087).
import { useNavigate } from "react-router-dom";
import { LibraryBook } from "../../../types/bibliotheque";
import { getLibraryCategoryLabel } from "../../../utils/libraryUtils";
import { getBookImageUrl, truncateDescription } from "./bookDisplay";
import { LibraryBooksTabProps } from "./bookForm";

const LibraryBookCard = ({
  book,
  mode,
  onOpenEditBook,
  onToggleBookRequests,
  onToggleBookAvailability,
  onDeleteBook,
}: Pick<
  LibraryBooksTabProps,
  "onOpenEditBook" | "onToggleBookRequests" | "onToggleBookAvailability" | "onDeleteBook"
> & { book: LibraryBook; mode: "catalog" | "mine" }) => {
  const navigate = useNavigate();
  return (
    <div
      key={`${mode}-${book.id}`}
      className="rounded-2xl border border-gray-200 bg-white shadow-sm hover:shadow-xl hover:-translate-y-0.5 transition-all overflow-hidden cursor-pointer"
      onClick={() => navigate(`/association/bibliotheque/books/${book.id}`)}
    >
      <div className="relative h-52 bg-gradient-to-br from-slate-100 to-slate-200">
        <img src={getBookImageUrl(book.imageUrl)} alt={book.title} className="h-full w-full object-cover" />
        <div className="absolute inset-0 bg-gradient-to-t from-black/60 via-black/20 to-transparent"></div>
        <div className="absolute bottom-3 left-3 right-3">
          <h4 className="font-semibold text-white line-clamp-1 drop-shadow">{book.title}</h4>
          <p className="text-xs text-white/90 line-clamp-1">{book.author}</p>
        </div>
        <div className="absolute top-3 left-3 flex gap-2">
          <span
            className={`px-2.5 py-1 rounded-full text-xs font-semibold ${
              book.isAvailableNow
                ? "bg-green-100/95 text-green-700 border border-green-200"
                : "bg-amber-100/95 text-amber-700 border border-amber-200"
            }`}
          >
            {book.isAvailableNow ? "Disponible" : "Indisponible"}
          </span>
          <span className="px-2.5 py-1 rounded-full text-xs font-semibold bg-white/90 text-gray-700 border border-gray-200">
            {getLibraryCategoryLabel(book.category)}
          </span>
        </div>
      </div>

      <div className="p-4">
        <div className="text-xs text-gray-500 mt-2 flex flex-wrap gap-3">
          <span>
            <i className="fa-solid fa-language mr-1" title="Langue"></i>
            {book.language || "N/A"}
          </span>
          <span>
            <i className="fa-regular fa-clock mr-1" title="Durée de prêt"></i>
            {book.defaultLoanDays || 21} jours
          </span>
          {book.pageCount ? (
            <span>
              <i className="fa-regular fa-file-lines mr-1" title="Nombre de pages"></i>
              {book.pageCount} pages
            </span>
          ) : null}
        </div>
        {book.description && <p className="text-sm text-gray-600 mt-2">{truncateDescription(book.description)}</p>}

        <div className="flex flex-wrap gap-2 mt-4">
          {mode === "mine" && (
            <>
              <button
                onClick={(e) => {
                  e.stopPropagation();
                  onToggleBookRequests(book.id);
                }}
                className="w-8 h-8 rounded-lg text-xs bg-indigo-100 text-indigo-700 flex items-center justify-center"
                title="Voir la file"
              >
                <i className="fa-solid fa-list-ol" title="Voir la file des demandes"></i>
              </button>
              <button
                onClick={(e) => {
                  e.stopPropagation();
                  onOpenEditBook(book);
                }}
                className="w-8 h-8 rounded-lg text-xs bg-blue-100 text-blue-700 flex items-center justify-center"
                title="Modifier"
              >
                <i className="fa-solid fa-pen" title="Modifier le livre"></i>
              </button>
              <button
                onClick={(e) => {
                  e.stopPropagation();
                  onToggleBookAvailability(book);
                }}
                className="w-8 h-8 rounded-lg text-xs bg-gray-100 text-gray-700 flex items-center justify-center"
                title={book.availabilityMode === "paused" ? "Reprendre" : "Mettre en pause"}
              >
                <i
                  className={`fa-solid ${book.availabilityMode === "paused" ? "fa-play" : "fa-pause"}`}
                  title={book.availabilityMode === "paused" ? "Reprendre la disponibilité" : "Mettre en pause"}
                ></i>
              </button>
              <button
                onClick={(e) => {
                  e.stopPropagation();
                  onDeleteBook(book.id);
                }}
                className="w-8 h-8 rounded-lg text-xs bg-red-100 text-red-700 flex items-center justify-center"
                title="Supprimer"
              >
                <i className="fa-solid fa-trash" title="Supprimer le livre"></i>
              </button>
            </>
          )}
        </div>
      </div>
    </div>
  );
};

export default LibraryBookCard;
