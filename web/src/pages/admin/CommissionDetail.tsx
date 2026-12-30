// EM-026 step 1: the administration of the commissions moved to the Espace Bureau.
// Only the « Candidatures » tab remains here (list, approve, reject), because the EB cannot
// decide an application yet. This screen and its three API routes go with EB-023
// (applications to the commissions, lot 1 on the EB side).
import { useState } from "react";
import { useParams, useNavigate } from "react-router-dom";
import { useAuth } from "../../contexts/AuthContext";
import {
  useCommission,
  useCommissionApplications,
  useApproveApplication,
  useRejectApplication,
} from "../../services/hooks/useCommissions";
import { FlexibleMemberEntry } from "../../types/commission";

const CommissionDetail = () => {
  const { id } = useParams();
  const navigate = useNavigate();
  const { user } = useAuth();
  const isSuperAdmin = user?.role === "super_admin";

  // Reject modal
  const [showRejectModal, setShowRejectModal] = useState(false);
  const [rejectApplicationId, setRejectApplicationId] = useState<string | null>(null);
  const [rejectReason, setRejectReason] = useState("");

  // Queries
  const { data: commission, isLoading } = useCommission(id || "");
  const { data: applicationsData, isLoading: loadingApplications } = useCommissionApplications(id || "", {
    status: "pending",
    limit: 50,
  });

  // Mutations
  const approveMutation = useApproveApplication();
  const rejectMutation = useRejectApplication();

  const handleApprove = (applicationId: string) => {
    if (!id) return;
    approveMutation.mutate({ commissionId: id, applicationId });
  };

  const handleReject = () => {
    if (!id || !rejectApplicationId) return;
    rejectMutation.mutate(
      {
        commissionId: id,
        applicationId: rejectApplicationId,
        data: rejectReason ? { reason: rejectReason } : undefined,
      },
      {
        onSuccess: () => {
          setShowRejectModal(false);
          setRejectApplicationId(null);
          setRejectReason("");
        },
      },
    );
  };

  const formatDate = (dateString: string) => {
    return new Date(dateString).toLocaleDateString("fr-FR", {
      day: "numeric",
      month: "long",
      year: "numeric",
    });
  };

  const backButton = (
    <button
      onClick={() => navigate("/admin/commissions")}
      className="flex items-center gap-2 text-gray-500 hover:text-gray-700 transition-colors"
    >
      <i className="fa-solid fa-arrow-left"></i>
      <span>Retour aux commissions</span>
    </button>
  );

  if (isLoading) {
    return (
      <div className="flex items-center justify-center min-h-[400px]">
        <i className="fa-solid fa-spinner fa-spin text-4xl text-primary"></i>
      </div>
    );
  }

  if (!commission) {
    return (
      <div className="space-y-6">
        {backButton}
        <div className="text-center py-12">
          <div className="w-20 h-20 bg-gray-100 rounded-full flex items-center justify-center mx-auto mb-4">
            <i className="fa-solid fa-people-group text-gray-400 text-3xl"></i>
          </div>
          <p className="text-gray-500 text-lg">Commission non trouvée</p>
        </div>
      </div>
    );
  }

  const canManage = isSuperAdmin || commission.isLeader;

  return (
    <div className="space-y-6">
      {backButton}

      {/* Header */}
      <div className="bg-white rounded-2xl shadow-lg border border-gray-200 p-4 sm:p-6 md:p-8">
        <div className="flex flex-wrap items-center gap-2 sm:gap-3 mb-2">
          <h1 className="text-xl sm:text-2xl md:text-3xl font-bold text-gray-900">{commission.name}</h1>
          <span
            className={`px-3 py-1 text-xs font-medium rounded-full whitespace-nowrap ${
              commission.status === "active" ? "bg-green-100 text-green-700" : "bg-gray-200 text-gray-600"
            }`}
          >
            {commission.status === "active" ? "Active" : "Archivée"}
          </span>
        </div>
        <p className="text-sm text-gray-500">
          La commission (réglages, équipe, responsable, archivage) se gère dans l&apos;Espace Bureau.
        </p>
      </div>

      {/* Applications */}
      <div className="bg-white rounded-2xl shadow-lg border border-gray-200">
        <div className="border-b border-gray-200 px-4 sm:px-6">
          <div className="py-3 sm:py-4 text-xs sm:text-sm font-medium border-b-2 border-primary text-primary w-max">
            <i className="fa-solid fa-paper-plane mr-1 sm:mr-2"></i>
            Candidatures ({applicationsData?.total || 0})
          </div>
        </div>

        <div className="p-4 sm:p-6">
          {canManage ? (
            <div className="space-y-3">
              {loadingApplications ? (
                <div className="flex items-center justify-center py-8">
                  <i className="fa-solid fa-spinner fa-spin text-2xl text-primary"></i>
                </div>
              ) : applicationsData?.data && applicationsData.data.length > 0 ? (
                (applicationsData.data as FlexibleMemberEntry[]).map((application) => {
                  const applicationId = application.id || "";
                  const userData = application.user || application;
                  const userId = userData.id || application.userId || application.user_id || "";
                  const firstName = userData.firstName || userData.first_name || "";
                  const lastName = userData.lastName || userData.last_name || "";
                  const email = userData.email || "";
                  const createdAt = application.createdAt || application.created_at || "";

                  return (
                    <div key={applicationId} className="p-3 sm:p-4 bg-yellow-50 rounded-xl border border-yellow-200">
                      <div className="flex flex-col sm:flex-row sm:items-start sm:justify-between gap-3 sm:gap-4">
                        <div className="flex-1 min-w-0">
                          <div className="flex items-center gap-3 mb-2">
                            <div className="w-9 h-9 sm:w-10 sm:h-10 bg-gradient-to-br from-yellow-400 to-orange-500 rounded-full flex items-center justify-center text-white text-sm sm:text-base font-medium flex-shrink-0">
                              {firstName[0] || "?"}
                              {lastName[0] || "?"}
                            </div>
                            <div className="min-w-0">
                              <div className="flex items-center gap-2">
                                <p className="font-medium text-gray-900 text-sm sm:text-base truncate">
                                  {firstName} {lastName}
                                </p>
                                {userId && (
                                  <a
                                    href={`/admin/membres/${userId}`}
                                    target="_blank"
                                    rel="noopener noreferrer"
                                    className="text-accent hover:text-accent/80 transition-colors flex-shrink-0"
                                    title="Voir le profil"
                                  >
                                    <i className="fa-solid fa-external-link text-xs"></i>
                                  </a>
                                )}
                              </div>
                              {email && <p className="text-xs sm:text-sm text-gray-500 truncate">{email}</p>}
                            </div>
                          </div>
                          <div className="ml-0 sm:ml-[52px]">
                            <p className="text-sm text-gray-700 mb-2 whitespace-pre-line">{application.reason}</p>
                            {createdAt && (
                              <p className="text-xs text-gray-500">Candidature soumise le {formatDate(createdAt)}</p>
                            )}
                          </div>
                        </div>

                        <div className="flex items-center gap-2 self-end sm:self-start flex-shrink-0">
                          <button
                            onClick={() => handleApprove(applicationId)}
                            disabled={approveMutation.isPending}
                            className="px-2.5 sm:px-3 py-1.5 bg-green-100 text-green-700 text-xs sm:text-sm font-medium rounded-lg hover:bg-green-200 transition-colors disabled:opacity-50"
                          >
                            {approveMutation.isPending ? (
                              <i className="fa-solid fa-spinner fa-spin"></i>
                            ) : (
                              <>
                                <i className="fa-solid fa-check mr-1"></i>
                                Approuver
                              </>
                            )}
                          </button>
                          <button
                            onClick={() => {
                              setRejectApplicationId(applicationId);
                              setShowRejectModal(true);
                            }}
                            className="px-2.5 sm:px-3 py-1.5 bg-red-100 text-red-700 text-xs sm:text-sm font-medium rounded-lg hover:bg-red-200 transition-colors"
                          >
                            <i className="fa-solid fa-xmark mr-1"></i>
                            Rejeter
                          </button>
                        </div>
                      </div>
                    </div>
                  );
                })
              ) : (
                <div className="text-center py-8">
                  <div className="w-16 h-16 bg-gray-100 rounded-full flex items-center justify-center mx-auto mb-4">
                    <i className="fa-solid fa-paper-plane text-gray-400 text-2xl"></i>
                  </div>
                  <p className="text-gray-500">Aucune candidature en attente</p>
                </div>
              )}
            </div>
          ) : (
            <p className="text-center text-gray-500 py-8">
              Seuls le responsable de la commission et les super admins décident des candidatures.
            </p>
          )}
        </div>
      </div>

      {/* Reject Modal */}
      {showRejectModal && (
        <div className="fixed inset-0 bg-black/50 backdrop-blur-sm z-50 flex items-center justify-center p-4">
          <div className="bg-white rounded-2xl shadow-2xl w-full max-w-md">
            <div className="p-6 border-b border-gray-200">
              <div className="flex items-center justify-between">
                <h3 className="text-xl font-bold text-gray-900">Rejeter la candidature</h3>
                <button
                  onClick={() => {
                    setShowRejectModal(false);
                    setRejectApplicationId(null);
                    setRejectReason("");
                  }}
                  className="text-gray-400 hover:text-gray-600 transition-colors"
                >
                  <i className="fa-solid fa-xmark text-xl"></i>
                </button>
              </div>
            </div>

            <div className="p-6">
              <label className="block text-sm font-medium text-gray-700 mb-2">Raison du rejet (optionnel)</label>
              <textarea
                value={rejectReason}
                onChange={(e) => setRejectReason(e.target.value)}
                rows={3}
                className="w-full px-4 py-3 border border-gray-300 rounded-xl focus:ring-2 focus:ring-primary/50 focus:border-primary outline-none transition-all resize-none"
                placeholder="Expliquez pourquoi la candidature est rejetée..."
              />
            </div>

            <div className="p-6 border-t border-gray-200 flex items-center justify-end gap-3">
              <button
                onClick={() => {
                  setShowRejectModal(false);
                  setRejectApplicationId(null);
                  setRejectReason("");
                }}
                className="px-4 py-2 text-gray-600 hover:text-gray-800 transition-colors"
              >
                Annuler
              </button>
              <button
                onClick={handleReject}
                disabled={rejectMutation.isPending}
                className="px-6 py-2 bg-red-500 text-white font-medium rounded-xl hover:bg-red-600 transition-colors disabled:opacity-50 flex items-center gap-2"
              >
                {rejectMutation.isPending ? (
                  <>
                    <i className="fa-solid fa-spinner fa-spin"></i>
                    Rejet...
                  </>
                ) : (
                  <>
                    <i className="fa-solid fa-xmark"></i>
                    Rejeter
                  </>
                )}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};

export default CommissionDetail;
