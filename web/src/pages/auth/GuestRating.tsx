import { useState } from "react";
import { Navigate, useLocation, useParams } from "react-router-dom";
import { useAuth } from "../../contexts/AuthContext";
import SessionRatingForm from "../../components/member/SessionRatingForm";

// EM-023: the one page a guest reaches once their session is over. Their token opens
// only the rating route, so the page calls nothing else (no layout, no session detail).
const GuestRating = () => {
  const { sessionId } = useParams<{ sessionId: string }>();
  const location = useLocation();
  const { user, isLoading, logout } = useAuth();
  const [rated, setRated] = useState(false);
  const title = (location.state as { title?: string } | null)?.title;

  if (isLoading) {
    return null;
  }
  if (!user || !sessionId) {
    return <Navigate to="/auth/login" replace state={{ from: location }} />;
  }

  return (
    <div className="min-h-screen bg-gradient-to-br from-gray-50 to-gray-100 flex items-center justify-center p-4">
      <div className="w-full max-w-lg space-y-4">
        <div className="text-center">
          <h1 className="text-2xl font-bold text-gray-900">Votre avis sur la séance</h1>
          {title && <p className="text-gray-600 mt-1">{title}</p>}
        </div>
        {rated ? (
          <div className="bg-white/80 rounded-2xl shadow-lg border border-gray-200/50 p-6 text-center space-y-4">
            <p className="text-gray-700">Merci pour votre avis. Il est enregistré de façon anonyme.</p>
            <button
              onClick={logout}
              className="px-4 py-2 border border-gray-200 rounded-xl text-gray-700 hover:bg-gray-50 transition-all"
            >
              Se déconnecter
            </button>
          </div>
        ) : (
          <SessionRatingForm sessionId={sessionId} onRated={() => setRated(true)} />
        )}
      </div>
    </div>
  );
};

export default GuestRating;
