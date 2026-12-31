import { useEffect, useRef, useState } from "react";
import { Link, useLocation, useNavigate, useSearchParams } from "react-router-dom";
import { useAuth } from "../../contexts/AuthContext";
import { useCheckScan, useScanAttendance } from "../../services/hooks/useAttendance";
import { getErrorMessage } from "../../utils/errorUtils";

// EM-017: the page the attendance QR opens, /presence?f=<window>&c=<code>. Outside the member
// layout: a guest registered to the session scans too. The code is checked by the API.
const SCAN_TOKEN_KEY = "presenceScanToken";

type Outcome = { kind: "done"; title: string; already: boolean } | { kind: "refused"; message: string };

const Presence = () => {
  const [params] = useSearchParams();
  const navigate = useNavigate();
  const location = useLocation();
  const { user, isLoading } = useAuth();
  const check = useCheckScan();
  const scan = useScanAttendance();
  const [outcome, setOutcome] = useState<Outcome | null>(null);
  const started = useRef(false);

  const windowId = params.get("f") || undefined;
  const code = params.get("c") || undefined;

  useEffect(() => {
    if (isLoading || started.current) return;
    started.current = true;
    const refuse = (error: unknown) =>
      setOutcome({ kind: "refused", message: getErrorMessage(error, "Présence non enregistrée.") });

    if (!user) {
      if (!windowId || !code) {
        setOutcome({ kind: "refused", message: "QR code incomplet. Scannez-le de nouveau." });
        return;
      }
      // Check the code now: it will have changed when the login is over.
      check.mutate(
        { windowId, code },
        {
          onSuccess: (response) => {
            sessionStorage.setItem(SCAN_TOKEN_KEY, response.data.scanToken);
            navigate("/auth/login", { replace: true, state: { from: { pathname: location.pathname } } });
          },
          onError: refuse,
        },
      );
      return;
    }

    const scanToken = sessionStorage.getItem(SCAN_TOKEN_KEY) || undefined;
    sessionStorage.removeItem(SCAN_TOKEN_KEY);
    scan.mutate(windowId && code ? { windowId, code } : { scanToken }, {
      onSuccess: (response) =>
        setOutcome({ kind: "done", title: response.data.sessionTitle, already: response.data.alreadyRecorded }),
      onError: refuse,
    });
  }, [isLoading, user, windowId, code, check, scan, navigate, location.pathname]);

  return (
    <div className="min-h-screen bg-gradient-to-br from-gray-50 to-gray-100 flex items-center justify-center p-4">
      <div className="w-full max-w-md bg-white/80 rounded-2xl shadow-lg border border-gray-200/50 p-6 text-center space-y-4">
        <h1 className="text-2xl font-bold text-gray-900">Présence à la séance</h1>
        {!outcome && (
          <p className="text-gray-600">
            <i className="fa-solid fa-circle-notch fa-spin mr-2"></i>
            Vérification du QR code…
          </p>
        )}
        {outcome?.kind === "done" && (
          <>
            <i className="fa-solid fa-circle-check text-4xl text-success"></i>
            <p className="text-gray-700">
              {outcome.already ? "Votre présence était déjà enregistrée" : "Votre présence est enregistrée"} pour «{" "}
              {outcome.title} ».
            </p>
          </>
        )}
        {outcome?.kind === "refused" && (
          <>
            <i className="fa-solid fa-circle-exclamation text-4xl text-warning"></i>
            <p className="text-gray-700">{outcome.message}</p>
          </>
        )}
        {outcome && user && (
          <Link to="/sessions" className="inline-block text-sm text-primary underline">
            Voir mes séances
          </Link>
        )}
      </div>
    </div>
  );
};

export default Presence;
