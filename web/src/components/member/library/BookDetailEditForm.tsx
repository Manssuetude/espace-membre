// Form to update the book, for its owner. Part of BibliothequeBookDetail (EM-087).
import { Dispatch, SetStateAction } from "react";
import { useUpdateLibraryBook } from "../../../services/hooks/useLibrary";
import { LibraryBookCategory } from "../../../types/bibliotheque";
import { LIBRARY_BOOK_CATEGORY_OPTIONS } from "../../../utils/libraryUtils";
import Dropdown from "../../Dropdown";
import { EditBookFormState } from "./bookDetail";

interface BookDetailEditFormProps {
  editBookForm: EditBookFormState;
  setEditBookForm: Dispatch<SetStateAction<EditBookFormState>>;
  setShowEditForm: Dispatch<SetStateAction<boolean>>;
  handleUpdateBook: () => void;
  updateBookMutation: ReturnType<typeof useUpdateLibraryBook>;
}

const BookDetailEditForm = ({
  editBookForm,
  setEditBookForm,
  setShowEditForm,
  handleUpdateBook,
  updateBookMutation,
}: BookDetailEditFormProps) => (
  <form
    onSubmit={(event) => {
      event.preventDefault();
      handleUpdateBook();
    }}
    className="rounded-xl border border-blue-200 bg-blue-50/40 p-4 space-y-3"
  >
    <div className="flex items-center justify-between">
      <h3 className="text-base font-semibold text-blue-900">Modifier le livre</h3>
      <button type="button" onClick={() => setShowEditForm(false)} className="text-xs text-blue-700 hover:underline">
        Fermer
      </button>
    </div>

    <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
      <input
        value={editBookForm.title}
        onChange={(event) => setEditBookForm((prev) => ({ ...prev, title: event.target.value }))}
        className="px-3 py-2 border border-gray-300 rounded-lg text-sm bg-white"
        placeholder="Titre"
        required
      />
      <input
        value={editBookForm.author}
        onChange={(event) => setEditBookForm((prev) => ({ ...prev, author: event.target.value }))}
        className="px-3 py-2 border border-gray-300 rounded-lg text-sm bg-white"
        placeholder="Auteur"
        required
      />
      <Dropdown
        options={LIBRARY_BOOK_CATEGORY_OPTIONS}
        value={editBookForm.category}
        onChange={(event) =>
          setEditBookForm((prev) => ({
            ...prev,
            category: (event.target.value as LibraryBookCategory | "") || "",
          }))
        }
        placeholder="Catégorie"
        className="w-full"
      />
      <input
        value={editBookForm.language}
        onChange={(event) => setEditBookForm((prev) => ({ ...prev, language: event.target.value }))}
        className="px-3 py-2 border border-gray-300 rounded-lg text-sm bg-white"
        placeholder="Langue"
      />
      <input
        type="number"
        min={7}
        max={90}
        value={editBookForm.defaultLoanDays}
        onChange={(event) =>
          setEditBookForm((prev) => ({
            ...prev,
            defaultLoanDays: Math.max(7, Math.min(90, Number(event.target.value) || 21)),
          }))
        }
        className="px-3 py-2 border border-gray-300 rounded-lg text-sm bg-white"
        placeholder="Durée de prêt"
      />
      <input
        type="number"
        min={1}
        value={editBookForm.pageCount}
        onChange={(event) =>
          setEditBookForm((prev) => ({
            ...prev,
            pageCount: event.target.value === "" ? "" : Number(event.target.value),
          }))
        }
        className="px-3 py-2 border border-gray-300 rounded-lg text-sm bg-white"
        placeholder="Nombre de pages"
      />
    </div>

    <textarea
      value={editBookForm.description}
      onChange={(event) => setEditBookForm((prev) => ({ ...prev, description: event.target.value }))}
      className="w-full px-3 py-2 border border-gray-300 rounded-lg text-sm bg-white min-h-[96px]"
      placeholder="Description"
    />

    <input
      type="file"
      accept="image/*"
      onChange={(event) => setEditBookForm((prev) => ({ ...prev, image: event.target.files?.[0] || null }))}
      className="w-full text-sm text-gray-600"
    />

    <div className="flex justify-end gap-2">
      <button
        type="button"
        onClick={() => setShowEditForm(false)}
        className="px-3 py-2 rounded-lg text-sm bg-gray-100 text-gray-700"
      >
        Annuler
      </button>
      <button
        type="submit"
        className="px-3 py-2 rounded-lg text-sm bg-blue-600 text-white disabled:opacity-60"
        disabled={updateBookMutation.isPending}
      >
        Enregistrer
      </button>
    </div>
  </form>
);

export default BookDetailEditForm;
