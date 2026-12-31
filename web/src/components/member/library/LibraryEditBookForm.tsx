// Form to update a book. Part of LibraryBooksTab (EM-087).
import { useEffect, useState } from "react";
import { LibraryBookCategory } from "../../../types/bibliotheque";
import { LIBRARY_BOOK_CATEGORY_OPTIONS } from "../../../utils/libraryUtils";
import Dropdown from "../../Dropdown";
import { LibraryBooksTabProps, LANGUAGE_OPTIONS } from "./bookForm";

const LibraryEditBookForm = ({
  editBookForm,
  onEditBookFieldChange,
  onUpdateBook,
  onCancelEditBook,
}: Pick<LibraryBooksTabProps, "editBookForm" | "onEditBookFieldChange" | "onUpdateBook" | "onCancelEditBook">) => {
  const [editImagePreviewUrl, setEditImagePreviewUrl] = useState<string | null>(null);

  useEffect(() => {
    if (!editBookForm.image) {
      setEditImagePreviewUrl(null);
      return;
    }
    const previewUrl = URL.createObjectURL(editBookForm.image);
    setEditImagePreviewUrl(previewUrl);
    return () => URL.revokeObjectURL(previewUrl);
  }, [editBookForm.image]);

  return (
    <form
      onSubmit={(e) => {
        e.preventDefault();
        onUpdateBook();
      }}
      className="mb-6 p-5 sm:p-6 bg-gradient-to-br from-white to-blue-50 rounded-2xl border border-blue-200 shadow-sm space-y-5"
    >
      <div className="flex items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <div className="w-9 h-9 rounded-lg bg-gradient-to-br from-accent/15 to-blue-600/10 flex items-center justify-center">
            <i className="fa-solid fa-pen text-accent"></i>
          </div>
          <h3 className="font-semibold text-gray-900">Modifier le livre</h3>
        </div>
        <button type="button" onClick={onCancelEditBook} className="text-xs text-gray-600 hover:underline">
          Fermer
        </button>
      </div>
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
        <div className="lg:col-span-2 grid grid-cols-1 md:grid-cols-2 gap-3">
          <div>
            <label className="block text-xs font-semibold text-gray-600 mb-1">Titre</label>
            <input
              required
              value={editBookForm.title ?? ""}
              onChange={(e) => onEditBookFieldChange("title", e.target.value)}
              placeholder="Ex: Clean Code"
              className="w-full px-3 py-2 border border-gray-300 rounded-xl text-sm bg-white"
            />
          </div>
          <div>
            <label className="block text-xs font-semibold text-gray-600 mb-1">Auteur</label>
            <input
              required
              value={editBookForm.author ?? ""}
              onChange={(e) => onEditBookFieldChange("author", e.target.value)}
              placeholder="Ex: Robert C. Martin"
              className="w-full px-3 py-2 border border-gray-300 rounded-xl text-sm bg-white"
            />
          </div>
          <div>
            <label className="block text-xs font-semibold text-gray-600 mb-1">Catégorie</label>
            <Dropdown
              value={editBookForm.category ?? ""}
              onChange={(e) => onEditBookFieldChange("category", e.target.value as LibraryBookCategory | "")}
              options={[{ value: "", label: "Choisir une catégorie" }, ...LIBRARY_BOOK_CATEGORY_OPTIONS]}
              className="py-2 text-sm"
            />
          </div>
          <div>
            <label className="block text-xs font-semibold text-gray-600 mb-1">Langue</label>
            <Dropdown
              value={editBookForm.language ?? "FR"}
              onChange={(e) => onEditBookFieldChange("language", e.target.value)}
              options={LANGUAGE_OPTIONS}
              className="py-2 text-sm"
            />
          </div>
          <div>
            <label className="block text-xs font-semibold text-gray-600 mb-1">Nombre de pages</label>
            <input
              type="number"
              min={1}
              value={editBookForm.pageCount ?? ""}
              onChange={(e) => onEditBookFieldChange("pageCount", e.target.value ? Number(e.target.value) : "")}
              placeholder="Ex: 320"
              className="w-full px-3 py-2 border border-gray-300 rounded-xl text-sm bg-white"
            />
          </div>
          <div>
            <label className="block text-xs font-semibold text-gray-600 mb-1">Durée de prêt souhaitée (jours)</label>
            <input
              type="number"
              min={7}
              max={90}
              value={editBookForm.defaultLoanDays ?? 21}
              onChange={(e) => onEditBookFieldChange("defaultLoanDays", Number(e.target.value) || 21)}
              placeholder="Entre 7 et 90"
              className="w-full px-3 py-2 border border-gray-300 rounded-xl text-sm bg-white"
            />
          </div>
        </div>

        <div className="space-y-2">
          <label className="block text-xs font-semibold text-gray-600">Miniature du livre</label>
          <div className="rounded-xl border border-gray-200 bg-white p-3">
            <div className="h-36 rounded-lg overflow-hidden bg-gray-100 flex items-center justify-center mb-2">
              {editImagePreviewUrl ? (
                <img src={editImagePreviewUrl} alt="Aperçu" className="w-full h-full object-cover" />
              ) : (
                <div className="text-center text-gray-400 text-xs">
                  <i className="fa-regular fa-image text-xl mb-1"></i>
                  <p>Aperçu image</p>
                </div>
              )}
            </div>
            <input
              type="file"
              accept="image/*"
              onChange={(e) => onEditBookFieldChange("image", e.target.files?.[0] || null)}
              className="w-full text-xs"
            />
          </div>
        </div>
      </div>

      <div>
        <label className="block text-xs font-semibold text-gray-600 mb-1">Description</label>
        <textarea
          value={editBookForm.description ?? ""}
          onChange={(e) => onEditBookFieldChange("description", e.target.value)}
          placeholder="Résumé, points clés, état du livre..."
          className="w-full px-3 py-2 border border-gray-300 rounded-xl text-sm min-h-[90px] bg-white"
        />
      </div>

      <div className="flex justify-end gap-2">
        <button
          type="button"
          onClick={onCancelEditBook}
          className="px-3 py-2 rounded-lg text-sm bg-gray-200 text-gray-700"
        >
          Annuler
        </button>
        <button
          type="submit"
          className="px-3 py-2 rounded-lg text-sm bg-gradient-to-r from-accent to-blue-600 text-white"
        >
          Enregistrer
        </button>
      </div>
    </form>
  );
};

export default LibraryEditBookForm;
