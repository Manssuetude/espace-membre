// Waiting list of the selected book. Part of LibraryBooksTab (EM-087).
import { LibraryBookRequest } from "../../../types/bibliotheque";
import { getMemberDisplayName } from "./bookDisplay";
import { LibraryBooksTabProps } from "./bookForm";

const LibraryBookRequestsPanel = ({
  isAdmin,
  currentUserId,
  selectedBookRequests,
  loadingBookRequests,
  dueDaysByRequest,
  statusColorMap,
  getStatusLabel,
  formatDate,
  getOfferCountdown,
  onAcceptRequest,
  onCancelRequest,
  onExpireRequest,
  onDueDaysChange,
  onCreateLoan,
}: Pick<
  LibraryBooksTabProps,
  | "isAdmin"
  | "currentUserId"
  | "selectedBookRequests"
  | "loadingBookRequests"
  | "dueDaysByRequest"
  | "statusColorMap"
  | "getStatusLabel"
  | "formatDate"
  | "getOfferCountdown"
  | "onAcceptRequest"
  | "onCancelRequest"
  | "onExpireRequest"
  | "onDueDaysChange"
  | "onCreateLoan"
>) => {
  return (
    <div className="mt-5 p-4 rounded-xl border border-gray-200 bg-gray-50">
      <h3 className="font-medium text-gray-900 mb-3">File d'attente du livre sélectionné</h3>
      {loadingBookRequests ? (
        <div className="flex justify-center py-6">
          <i className="fa-solid fa-spinner fa-spin text-primary"></i>
        </div>
      ) : selectedBookRequests.length === 0 ? (
        <div className="py-6 px-4 rounded-xl border border-dashed border-gray-300 bg-white text-center">
          <div className="w-10 h-10 mx-auto rounded-lg bg-indigo-100 text-indigo-700 flex items-center justify-center mb-2">
            <i className="fa-solid fa-list-check"></i>
          </div>
          <p className="text-sm font-medium text-gray-800">Aucune requête pour ce livre</p>
          <p className="text-xs text-gray-500 mt-1">Les demandes apparaîtront ici.</p>
        </div>
      ) : (
        <div className="space-y-3">
          {selectedBookRequests.map((request: LibraryBookRequest) => {
            const isRequester = (request.borrowerId || request.requesterId) === currentUserId;
            const requestOwnerId = request.ownerId || request.book?.ownerId;
            const canCreateLoan = requestOwnerId === currentUserId;
            const dueDays = dueDaysByRequest[request.id] || request.book?.defaultLoanDays || 21;
            const countdown = getOfferCountdown(request.offerExpiresAt);
            const borrowerDisplayName = getMemberDisplayName(request.borrower || request.requester);

            return (
              <div key={request.id} className="p-3 rounded-lg border border-gray-200 bg-white">
                <div className="flex flex-col md:flex-row md:items-center md:justify-between gap-2">
                  <div>
                    <p className="text-sm font-medium text-gray-900">{borrowerDisplayName}</p>
                    <p className="text-xs text-gray-500">Créée le {formatDate(request.createdAt)}</p>
                    {countdown && <p className="text-xs text-amber-700">{countdown}</p>}
                  </div>
                  <span
                    className={`px-2 py-0.5 rounded-full text-xs font-medium ${statusColorMap[request.status] || "bg-gray-100 text-gray-700"}`}
                  >
                    {getStatusLabel(request.status)}
                  </span>
                </div>

                <div className="mt-2 flex flex-wrap gap-2 items-center">
                  {isRequester && request.status === "offered" && (
                    <button
                      onClick={() => onAcceptRequest(request.id)}
                      className="px-3 py-1.5 rounded-lg text-xs bg-green-100 text-green-700"
                    >
                      Accepter
                    </button>
                  )}

                  {(isRequester || canCreateLoan) && ["queued", "offered", "accepted"].includes(request.status) && (
                    <button
                      onClick={() => onCancelRequest(request.id)}
                      className="px-3 py-1.5 rounded-lg text-xs bg-red-100 text-red-700"
                    >
                      Annuler
                    </button>
                  )}

                  {isAdmin && ["queued", "offered"].includes(request.status) && (
                    <button
                      onClick={() => onExpireRequest(request.id)}
                      className="px-3 py-1.5 rounded-lg text-xs bg-gray-200 text-gray-700"
                    >
                      Forcer expiration
                    </button>
                  )}

                  {canCreateLoan && request.status === "accepted" && (
                    <>
                      <label className="text-xs text-gray-500">Durée (échéance finalisée à l'activation)</label>
                      <input
                        type="number"
                        min={7}
                        max={90}
                        value={dueDays}
                        onChange={(e) => onDueDaysChange(request.id, Number(e.target.value) || 21)}
                        className="w-20 px-2 py-1 border border-gray-300 rounded text-xs"
                      />
                      <button
                        onClick={() => onCreateLoan(request, dueDays)}
                        className="px-3 py-1.5 rounded-lg text-xs bg-indigo-100 text-indigo-700"
                      >
                        Créer prêt
                      </button>
                    </>
                  )}
                </div>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
};

export default LibraryBookRequestsPanel;
