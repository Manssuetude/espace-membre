import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { useAuth } from "../../contexts/AuthContext";
import {
  useCommissions,
  useMyCommissions,
  useMyApplications,
  useApplyToCommission,
  useWithdrawApplication,
} from "../../services/hooks/useCommissions";
import {
  MyCommissionWithSnakeCaseFallback,
  MyCommissionApplicationWithSnakeCaseFallback,
  CommissionWithSnakeCaseFallback,
} from "../../types/commission";
import Pagination from "../../components/Pagination";
import CommissionApplyModal from "../../components/member/commissions/CommissionApplyModal";
import WithdrawApplicationModal from "../../components/member/commissions/WithdrawApplicationModal";
import MyApplicationsSection from "../../components/member/commissions/MyApplicationsSection";
import { lastRejectedApplication, leaderNames, pendingApplication } from "../../utils/commissionUtils";

const Commissions = () => {
  const navigate = useNavigate();
  const { user } = useAuth();
  const isGuest = user?.role === "guest";

  const [page, setPage] = useState(1);
  const [statusFilter, setStatusFilter] = useState<"active" | "archived" | undefined>("active");
  const [selectedCommission, setSelectedCommission] = useState<CommissionWithSnakeCaseFallback | null>(null);
  const [showApplyModal, setShowApplyModal] = useState(false);
  const [applyReason, setApplyReason] = useState("");
  const [showWithdrawModal, setShowWithdrawModal] = useState(false);
  const [withdrawCommissionId, setWithdrawCommissionId] = useState<string | null>(null);

  const { data: commissionsData, isLoading: loadingCommissions } = useCommissions({
    status: statusFilter,
    page,
    limit: 10,
  });

  const { data: myCommissions, isLoading: loadingMyCommissions } = useMyCommissions();
  const { data: myApplications, isLoading: loadingMyApplications } = useMyApplications();

  const applyMutation = useApplyToCommission();
  const withdrawMutation = useWithdrawApplication();

  const handleApply = () => {
    if (!selectedCommission || applyReason.trim().length < 10) return;
    applyMutation.mutate(
      { id: selectedCommission.id, data: { reason: applyReason } },
      {
        onSuccess: () => {
          setShowApplyModal(false);
          setSelectedCommission(null);
          setApplyReason("");
        },
      },
    );
  };

  const handleWithdraw = () => {
    if (!withdrawCommissionId) return;
    withdrawMutation.mutate(withdrawCommissionId, {
      onSuccess: () => {
        setShowWithdrawModal(false);
        setWithdrawCommissionId(null);
      },
    });
  };

  const isMemberOf = (commissionId: string): boolean => {
    return myCommissions?.some((c) => c.id === commissionId) || false;
  };

  const formatDate = (dateString: string) => {
    return new Date(dateString).toLocaleDateString("fr-FR", {
      day: "numeric",
      month: "long",
      year: "numeric",
    });
  };

  return (
    <div className="space-y-8">
      {/* Header */}
      <div className="bg-gradient-to-br from-primary/10 via-red-50 to-orange-50 rounded-2xl p-6 sm:p-8 border border-primary/20">
        <div className="flex items-center gap-4 mb-4">
          <div className="w-14 h-14 bg-gradient-to-br from-primary to-red-600 rounded-xl flex items-center justify-center shadow-lg">
            <i className="fa-solid fa-people-group text-white text-2xl"></i>
          </div>
          <div>
            <h1 className="text-2xl sm:text-3xl font-bold text-gray-900">Commissions</h1>
            <p className="text-gray-600">Groupes de travail de l'association</p>
          </div>
        </div>
        <p className="text-gray-700 leading-relaxed">
          Les commissions sont des groupes de membres qui travaillent ensemble sur des missions spécifiques pour
          soutenir l'association. Vous pouvez candidater pour rejoindre une commission.
        </p>
      </div>

      {/* My Commissions Section */}
      {!isGuest && (
        <section className="bg-white rounded-2xl shadow-lg p-6">
          <div className="flex items-center gap-3 mb-6">
            <div className="w-10 h-10 bg-gradient-to-br from-accent to-blue-600 rounded-lg flex items-center justify-center">
              <i className="fa-solid fa-id-badge text-white"></i>
            </div>
            <h2 className="text-xl font-bold text-gray-900">Mes commissions</h2>
          </div>

          {loadingMyCommissions ? (
            <div className="flex items-center justify-center py-8">
              <i className="fa-solid fa-spinner fa-spin text-2xl text-primary"></i>
            </div>
          ) : myCommissions && myCommissions.length > 0 ? (
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              {(myCommissions as MyCommissionWithSnakeCaseFallback[]).map((commission) => {
                const isLeader = commission.isLeader ?? commission.is_leader ?? false;
                const memberCount = commission.memberCount ?? commission.member_count ?? 0;
                const joinedAt = commission.joinedAt || commission.joined_at || "";

                return (
                  <div
                    key={commission.id}
                    className="bg-gradient-to-br from-accent/5 to-blue-50 rounded-xl p-5 border border-accent/20 cursor-pointer hover:shadow-md transition-all"
                    onClick={() => navigate(`/association/commissions/${commission.id}`)}
                  >
                    <div className="flex items-start justify-between mb-3">
                      <h3 className="font-semibold text-gray-900">{commission.name}</h3>
                      {isLeader && (
                        <span className="px-2 py-1 bg-yellow-100 text-yellow-700 text-xs font-medium rounded-full">
                          <i className="fa-solid fa-crown mr-1"></i>
                          Leader
                        </span>
                      )}
                    </div>
                    {commission.description && (
                      <p className="text-sm text-gray-600 mb-3 line-clamp-2 whitespace-pre-line">
                        {commission.description}
                      </p>
                    )}
                    <div className="flex items-center justify-between text-xs text-gray-500">
                      <span>
                        <i className="fa-solid fa-users mr-1"></i>
                        {memberCount} membre{memberCount > 1 ? "s" : ""}
                      </span>
                      {joinedAt && <span>Rejoint le {formatDate(joinedAt)}</span>}
                    </div>
                  </div>
                );
              })}
            </div>
          ) : (
            <div className="text-center py-8">
              <div className="w-16 h-16 bg-gray-100 rounded-full flex items-center justify-center mx-auto mb-4">
                <i className="fa-solid fa-users text-gray-400 text-2xl"></i>
              </div>
              <p className="text-gray-500">Vous n'êtes membre d'aucune commission</p>
              <p className="text-sm text-gray-400 mt-1">Candidatez à une commission pour y participer</p>
            </div>
          )}
        </section>
      )}

      {!isGuest && myApplications && myApplications.length > 0 && (
        <MyApplicationsSection
          applications={myApplications as MyCommissionApplicationWithSnakeCaseFallback[]}
          loading={loadingMyApplications}
          formatDate={formatDate}
          onWithdraw={(commissionId) => {
            setWithdrawCommissionId(commissionId);
            setShowWithdrawModal(true);
          }}
        />
      )}

      {/* All Commissions Section */}
      <section className="bg-white rounded-2xl shadow-lg p-6">
        <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4 mb-6">
          <div className="flex items-center gap-3">
            <div className="w-10 h-10 bg-gradient-to-br from-primary to-red-600 rounded-lg flex items-center justify-center">
              <i className="fa-solid fa-list text-white"></i>
            </div>
            <h2 className="text-xl font-bold text-gray-900">Toutes les commissions</h2>
          </div>

          <div className="flex items-center gap-2">
            <button
              onClick={() => setStatusFilter("active")}
              className={`px-4 py-2 rounded-lg text-sm font-medium transition-all ${
                statusFilter === "active" ? "bg-primary text-white" : "bg-gray-100 text-gray-600 hover:bg-gray-200"
              }`}
            >
              Actives
            </button>
            <button
              onClick={() => setStatusFilter("archived")}
              className={`px-4 py-2 rounded-lg text-sm font-medium transition-all ${
                statusFilter === "archived" ? "bg-gray-700 text-white" : "bg-gray-100 text-gray-600 hover:bg-gray-200"
              }`}
            >
              Archivées
            </button>
          </div>
        </div>

        {loadingCommissions ? (
          <div className="flex items-center justify-center py-12">
            <i className="fa-solid fa-spinner fa-spin text-3xl text-primary"></i>
          </div>
        ) : commissionsData && commissionsData.data.length > 0 ? (
          <>
            <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
              {(commissionsData.data as CommissionWithSnakeCaseFallback[]).map((commission) => {
                const pendingApp = pendingApplication(myApplications, commission.id);
                const rejectedApp = lastRejectedApplication(myApplications, commission.id);
                const isMember = isMemberOf(commission.id);
                const memberCount = commission.memberCount ?? commission.member_count ?? 0;
                const maxMembers = commission.maxMembers ?? commission.max_members;
                const createdAt = commission.createdAt || commission.created_at || "";
                const leadersLabel = leaderNames(commission);
                const isFull = maxMembers !== null && maxMembers !== undefined && memberCount >= maxMembers;

                return (
                  <div
                    key={commission.id}
                    className="bg-gradient-to-br from-gray-50 to-white rounded-xl p-5 border border-gray-200 hover:shadow-md transition-all cursor-pointer"
                    onClick={() => navigate(`/association/commissions/${commission.id}`)}
                  >
                    <div className="flex items-start justify-between mb-3">
                      <div className="flex-1">
                        <div className="flex items-center gap-2">
                          <h3 className="font-semibold text-gray-900">{commission.name}</h3>
                          {commission.status === "archived" && (
                            <span className="px-2 py-0.5 bg-gray-200 text-gray-600 text-xs rounded-full">Archivée</span>
                          )}
                        </div>
                        {leadersLabel && (
                          <p className="text-sm text-gray-500 mt-1">
                            <i className="fa-solid fa-crown text-yellow-500 mr-1"></i>
                            {leadersLabel}
                          </p>
                        )}
                      </div>
                      <div className="flex items-center gap-2 text-sm text-gray-500">
                        <i className="fa-solid fa-users"></i>
                        <span>
                          {memberCount}
                          {maxMembers !== null && maxMembers !== undefined && ` / ${maxMembers}`}
                        </span>
                      </div>
                    </div>

                    {commission.description && (
                      <p className="text-sm text-gray-600 mb-4 line-clamp-2 whitespace-pre-line">
                        {commission.description}
                      </p>
                    )}

                    {!isMember && rejectedApp && (
                      <p className="text-sm text-red-600 mb-3 line-clamp-2">
                        <i className="fa-solid fa-circle-info mr-1"></i>
                        Candidature refusée
                        {rejectedApp.rejectionReason ? ` : ${rejectedApp.rejectionReason}` : ""}
                      </p>
                    )}

                    <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-2 pt-3 border-t border-gray-100">
                      {isMember ? (
                        <span className="px-3 py-1.5 bg-green-100 text-green-700 text-sm font-medium rounded-lg">
                          <i className="fa-solid fa-check mr-1"></i>
                          Membre
                        </span>
                      ) : pendingApp ? (
                        <span className="px-3 py-1.5 bg-yellow-100 text-yellow-700 text-sm font-medium rounded-lg">
                          <i className="fa-solid fa-clock mr-1"></i>
                          Candidature en cours
                        </span>
                      ) : isGuest ? (
                        <span className="text-sm text-gray-500 italic">Connectez-vous pour candidater</span>
                      ) : commission.status === "archived" ? (
                        <span className="text-sm text-gray-500 italic">Commission archivée</span>
                      ) : isFull ? (
                        <span className="text-sm text-gray-500 italic">Commission complète</span>
                      ) : (commission.applicationsOpen ?? commission.applications_open) === false ? (
                        <span className="text-sm text-gray-500 italic">Candidatures fermées</span>
                      ) : (
                        <button
                          onClick={(e) => {
                            e.stopPropagation();
                            setSelectedCommission(commission);
                            setShowApplyModal(true);
                          }}
                          className="px-4 py-2 bg-primary text-white text-sm font-medium rounded-lg hover:bg-primary/90 transition-colors"
                        >
                          <i className="fa-solid fa-paper-plane mr-2"></i>
                          {rejectedApp ? "Candidater de nouveau" : "Candidater"}
                        </button>
                      )}

                      {createdAt && <span className="text-xs text-gray-400">Créée le {formatDate(createdAt)}</span>}
                    </div>
                  </div>
                );
              })}
            </div>

            {commissionsData.totalPages > 1 && (
              <div className="mt-6">
                <Pagination currentPage={page} totalPages={commissionsData.totalPages} onPageChange={setPage} />
              </div>
            )}
          </>
        ) : (
          <div className="text-center py-12">
            <div className="w-20 h-20 bg-gray-100 rounded-full flex items-center justify-center mx-auto mb-4">
              <i className="fa-solid fa-people-group text-gray-400 text-3xl"></i>
            </div>
            <p className="text-gray-500 text-lg">Aucune commission trouvée</p>
            <p className="text-sm text-gray-400 mt-1">
              {statusFilter === "active" ? "Aucune commission active pour le moment" : "Aucune commission archivée"}
            </p>
          </div>
        )}
      </section>

      {showApplyModal && selectedCommission && (
        <CommissionApplyModal
          commission={selectedCommission}
          reason={applyReason}
          pending={applyMutation.isPending}
          onReasonChange={setApplyReason}
          onClose={() => {
            setShowApplyModal(false);
            setSelectedCommission(null);
            setApplyReason("");
          }}
          onSubmit={handleApply}
        />
      )}

      {showWithdrawModal && (
        <WithdrawApplicationModal
          pending={withdrawMutation.isPending}
          onClose={() => {
            setShowWithdrawModal(false);
            setWithdrawCommissionId(null);
          }}
          onConfirm={handleWithdraw}
        />
      )}
    </div>
  );
};

export default Commissions;
