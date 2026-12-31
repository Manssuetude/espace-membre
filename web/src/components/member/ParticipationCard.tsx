import { useParams } from "react-router-dom";
import { useRegisterForSession, useUnregisterFromSession } from "../../services/hooks/useSessions";
import { useAuth } from "../../contexts/AuthContext";

interface ParticipationCardProps {
  isMobile?: boolean;
  isRegistered?: boolean;
  isPastSession?: boolean;
  // EM-016: closed when the session starts; when full, the message set in the EB.
  registrationOpen?: boolean;
  isFull?: boolean;
  fullMessage?: string | null;
}

const ParticipationCard = ({
  isMobile = false,
  isRegistered = false,
  isPastSession = false,
  registrationOpen = true,
  isFull = false,
  fullMessage,
}: ParticipationCardProps) => {
  const { id } = useParams();
  const { user } = useAuth();
  const isGuest = user?.role === "guest";
  const registerForSession = useRegisterForSession();
  const unregisterFromSession = useUnregisterFromSession();

  const baseClasses = "bg-gradient-to-br from-primary via-red-500 to-secondary rounded-2xl shadow-2xl p-6 text-white";
  const displayClasses = isMobile ? "lg:hidden mb-6" : "hidden lg:block";

  const handleRegister = () => {
    if (!id || isPastSession || !registrationOpen || isFull) return;
    registerForSession.mutate(id);
  };

  const handleUnregister = () => {
    if (!id || isPastSession || !registrationOpen) return;
    unregisterFromSession.mutate(id);
  };

  return (
    <div className={`${baseClasses} ${displayClasses}`}>
      <h3 className="text-lg font-semibold mb-4 flex items-center">
        <i className={`fa-solid ${isRegistered ? "fa-user-check" : "fa-user-plus"} mr-2`}></i>
        Ma participation
      </h3>
      {isRegistered ? (
        <>
          <div className="bg-white/20 backdrop-blur-xl rounded-xl p-4 mb-4">
            <div className="flex items-center justify-between mb-2">
              <span className="text-sm">Statut</span>
              <span className="px-3 py-1 bg-success/30 backdrop-blur-xl rounded-lg text-sm font-semibold">
                <i className="fa-solid fa-check mr-1"></i>
                Inscrit
              </span>
            </div>
            <p className="text-xs text-white/80">Vous êtes inscrit à cette session</p>
          </div>
          <button
            onClick={handleUnregister}
            disabled={unregisterFromSession.isPending || isPastSession || !registrationOpen}
            className="w-full px-4 py-3 bg-white/10 backdrop-blur-xl border border-white/30 text-white rounded-xl font-medium hover:bg-white/20 transition-all disabled:opacity-50 disabled:cursor-not-allowed"
          >
            {unregisterFromSession.isPending ? (
              <>
                <i className="fa-solid fa-spinner fa-spin mr-2"></i>
                Annulation...
              </>
            ) : (
              <>
                <i className="fa-solid fa-times mr-2"></i>
                Annuler ma participation
              </>
            )}
          </button>
        </>
      ) : isGuest ? (
        <div className="bg-white/20 backdrop-blur-xl rounded-xl p-4">
          <p className="text-sm text-white/90">
            L'inscription aux séances est réservée aux membres. Pour participer, une invitation est nécessaire.
          </p>
        </div>
      ) : !isPastSession && !registrationOpen ? (
        <div className="bg-white/20 backdrop-blur-xl rounded-xl p-4">
          <p className="text-sm text-white/90">Les inscriptions sont fermées : la séance a commencé.</p>
        </div>
      ) : !isPastSession && isFull ? (
        <div className="bg-white/20 backdrop-blur-xl rounded-xl p-4">
          <p className="text-sm text-white/90">{fullMessage || "Cette séance est complète."}</p>
        </div>
      ) : (
        <>
          <div className="bg-white/20 backdrop-blur-xl rounded-xl p-4 mb-4">
            <div className="flex items-center justify-between mb-2">
              <span className="text-sm">Statut</span>
              <span className="px-3 py-1 bg-warning/30 backdrop-blur-xl rounded-lg text-sm font-semibold">
                <i className="fa-solid fa-clock mr-1"></i>
                Non inscrit
              </span>
            </div>
            <p className="text-xs text-white/80">Vous n'êtes pas encore inscrit à cette session</p>
          </div>
          <button
            onClick={handleRegister}
            disabled={registerForSession.isPending || isPastSession}
            className="w-full px-4 py-3 bg-white/10 backdrop-blur-xl border border-white/30 text-white rounded-xl font-medium hover:bg-white/20 transition-all disabled:opacity-50 disabled:cursor-not-allowed"
          >
            {registerForSession.isPending ? (
              <>
                <i className="fa-solid fa-spinner fa-spin mr-2"></i>
                Inscription...
              </>
            ) : (
              <>
                <i className="fa-solid fa-user-plus mr-2"></i>
                S'inscrire à la session
              </>
            )}
          </button>
        </>
      )}
    </div>
  );
};

export default ParticipationCard;
