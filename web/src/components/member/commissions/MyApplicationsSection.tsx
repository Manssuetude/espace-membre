import { MyCommissionApplicationWithSnakeCaseFallback } from "../../../types/commission";

interface MyApplicationsSectionProps {
  applications: MyCommissionApplicationWithSnakeCaseFallback[];
  loading: boolean;
  formatDate: (dateString: string) => string;
  onWithdraw: (commissionId: string) => void;
}

/** The member's applications to commissions, with the withdrawal of a pending one. */
const MyApplicationsSection = ({ applications, loading, formatDate, onWithdraw }: MyApplicationsSectionProps) => (
  <section className="bg-white rounded-2xl shadow-lg p-6">
    <div className="flex items-center gap-3 mb-6">
      <div className="w-10 h-10 bg-gradient-to-br from-secondary to-orange-600 rounded-lg flex items-center justify-center">
        <i className="fa-solid fa-paper-plane text-white"></i>
      </div>
      <h2 className="text-xl font-bold text-gray-900">Mes candidatures</h2>
    </div>

    {loading ? (
      <div className="flex items-center justify-center py-8">
        <i className="fa-solid fa-spinner fa-spin text-2xl text-primary"></i>
      </div>
    ) : (
      <div className="space-y-3">
        {applications.map((application) => {
          const commissionName = application.commissionName || application.commission_name || "";
          const commissionId = application.commissionId || application.commission_id || "";
          const createdAt = application.createdAt || application.created_at || "";
          const rejectionReason = application.rejectionReason || application.rejection_reason || "";

          return (
            <div
              key={application.id}
              className={`rounded-xl p-4 border ${
                application.status === "pending"
                  ? "bg-yellow-50 border-yellow-200"
                  : application.status === "approved"
                    ? "bg-green-50 border-green-200"
                    : "bg-red-50 border-red-200"
              }`}
            >
              <div className="flex flex-col sm:flex-row sm:items-start sm:justify-between gap-3">
                <div className="flex-1 min-w-0">
                  <h4 className="font-semibold text-gray-900">{commissionName}</h4>
                  <p className="text-sm text-gray-600 mt-1 line-clamp-2 whitespace-pre-line">{application.reason}</p>
                  {createdAt && <p className="text-xs text-gray-500 mt-2">Soumise le {formatDate(createdAt)}</p>}
                  {rejectionReason && (
                    <p className="text-sm text-red-600 mt-2">
                      <i className="fa-solid fa-circle-info mr-1"></i>
                      {rejectionReason}
                    </p>
                  )}
                </div>
                <div className="flex sm:flex-col items-center sm:items-end gap-2">
                  <span
                    className={`px-3 py-1 text-xs font-medium rounded-full whitespace-nowrap ${
                      application.status === "pending"
                        ? "bg-yellow-100 text-yellow-700"
                        : application.status === "approved"
                          ? "bg-green-100 text-green-700"
                          : "bg-red-100 text-red-700"
                    }`}
                  >
                    {application.status === "pending"
                      ? "En attente"
                      : application.status === "approved"
                        ? "Approuvée"
                        : "Rejetée"}
                  </span>
                  {application.status === "pending" && (
                    <button
                      onClick={() => onWithdraw(commissionId)}
                      className="text-xs text-red-600 hover:text-red-700 transition-colors"
                    >
                      <i className="fa-solid fa-xmark mr-1"></i>
                      Retirer
                    </button>
                  )}
                </div>
              </div>
            </div>
          );
        })}
      </div>
    )}
  </section>
);

export default MyApplicationsSection;
