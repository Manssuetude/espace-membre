// Form to propose a book. Part of LibraryBooksTab (EM-087).
import { useEffect, useState } from "react";
import { LibraryBookCategory } from "../../../types/bibliotheque";
import { LIBRARY_BOOK_CATEGORY_OPTIONS } from "../../../utils/libraryUtils";
import Dropdown from "../../Dropdown";
import { LibraryBooksTabProps, LANGUAGE_OPTIONS } from "./bookForm";

const LibraryNewBookForm = ({
  newBookForm,
  onNewBookFieldChange,
  onCreateBook,
}: Pick<LibraryBooksTabProps, "newBookForm" | "onNewBookFieldChange" | "onCreateBook">) => {
  const [newImagePreviewUrl, setNewImagePreviewUrl] = useState<string | null>(null);

  useEffect(() => {
    if (!newBookForm.image) {
      setNewImagePreviewUrl(null);
      return;
    }
    const previewUrl = URL.createObjectURL(newBookForm.image);
    setNewImagePreviewUrl(previewUrl);
    return () => URL.revokeObjectURL(previewUrl);
  }, [newBookForm.image]);

  return (
    <form
      onSubmit={(e) => {
        e.preventDefault();
        onCreateBook();
      }}
      className="mb-6 p-5 sm:p-6 bg-gradient-to-br from-white to-slate-50 rounded-2xl border border-gray-200 shadow-sm space-y-5"
    >
      <div className="flex items-center gap-2">
        <div className="w-9 h-9 rounded-lg bg-gradient-to-br from-primary/15 to-red-500/10 flex items-center justify-center">
          <i className="fa-solid fa-book text-primary"></i>
        </div>
        <h3 className="font-semibold text-gray-900">Nouveau livre</h3>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
        <div className="lg:col-span-2 grid grid-cols-1 md:grid-cols-2 gap-3">
          <div>
            <label className="block text-xs font-semibold text-gray-600 mb-1">Titre</label>
            <input
              required
              value={newBookForm.title ?? ""}
              onChange={(e) => onNewBookFieldChange("title", e.target.value)}
              placeholder="Ex: Clean Code"
              className="w-full px-3 py-2 border border-gray-300 rounded-xl text-sm bg-white"
            />
          </div>
          <div>
            <label className="block text-xs font-semibold text-gray-600 mb-1">Auteur</label>
            <input
              required
              value={newBookForm.author ?? ""}
              onChange={(e) => onNewBookFieldChange("author", e.target.value)}
              placeholder="Ex: Robert C. Martin"
              className="w-full px-3 py-2 border border-gray-300 rounded-xl text-sm bg-white"
            />
          </div>
          <div>
            <label className="block text-xs font-semibold text-gray-600 mb-1">Catégorie</label>
            <Dropdown
              value={newBookForm.category ?? ""}
              onChange={(e) => onNewBookFieldChange("category", e.target.value as LibraryBookCategory | "")}
              options={[{ value: "", label: "Choisir une catégorie" }, ...LIBRARY_BOOK_CATEGORY_OPTIONS]}
              className="py-2 text-sm"
            />
          </div>
          <div>
            <label className="block text-xs font-semibold text-gray-600 mb-1">Langue</label>
            <Dropdown
              value={newBookForm.language ?? "FR"}
              onChange={(e) => onNewBookFieldChange("language", e.target.value)}
              options={LANGUAGE_OPTIONS}
              className="py-2 text-sm"
            />
          </div>
          <div>
            <label className="block text-xs font-semibold text-gray-600 mb-1">Nombre de pages</label>
            <input
              type="number"
              min={1}
              value={newBookForm.pageCount ?? ""}
              onChange={(e) => onNewBookFieldChange("pageCount", e.target.value ? Number(e.target.value) : "")}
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
              value={newBookForm.defaultLoanDays ?? 21}
              onChange={(e) => onNewBookFieldChange("defaultLoanDays", Number(e.target.value) || 21)}
              placeholder="Entre 7 et 90"
              className="w-full px-3 py-2 border border-gray-300 rounded-xl text-sm bg-white"
            />
          </div>
        </div>

        <div className="space-y-2">
          <label className="block text-xs font-semibold text-gray-600">Miniature du livre</label>
          <div className="rounded-xl border border-gray-200 bg-white p-3">
            <div className="h-36 rounded-lg overflow-hidden bg-gray-100 flex items-center justify-center mb-2">
              {newImagePreviewUrl ? (
                <img src={newImagePreviewUrl} alt="Aperçu" className="w-full h-full object-cover" />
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
              onChange={(e) => onNewBookFieldChange("image", e.target.files?.[0] || null)}
              className="w-full text-xs"
            />
          </div>
        </div>
      </div>

      <div>
        <label className="block text-xs font-semibold text-gray-600 mb-1">Description</label>
        <textarea
          value={newBookForm.description ?? ""}
          onChange={(e) => onNewBookFieldChange("description", e.target.value)}
          placeholder="Résumé, points clés, état du livre..."
          className="w-full px-3 py-2 border border-gray-300 rounded-xl text-sm min-h-[90px] bg-white"
        />
      </div>

      <div className="flex justify-end">
        <button
          type="submit"
          className="px-3 py-2 rounded-lg text-sm bg-gradient-to-r from-primary to-red-500 text-white"
        >
          Publier
        </button>
      </div>
    </form>
  );
};

export default LibraryNewBookForm;
