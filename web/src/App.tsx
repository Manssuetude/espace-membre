import { lazy, Suspense } from "react";
import { BrowserRouter as Router, Routes, Route, Navigate } from "react-router-dom";
import MemberLayout from "./components/layouts/MemberLayout";
import AdminLayout from "./components/layouts/AdminLayout";
import ProtectedRoute from "./components/ProtectedRoute";
import BlockGuestRoute from "./components/BlockGuestRoute";
import Login from "./pages/auth/Login";
import VerifyOTP from "./pages/auth/VerifyOTP";
import InvitationPage from "./pages/auth/InvitationPage";
import GuestRating from "./pages/auth/GuestRating";
import Presence from "./pages/auth/Presence";
import NotFound from "./pages/NotFound";
import Dashboard from "./pages/member/Dashboard";
import Sessions from "./pages/member/Sessions";
import SessionDetail from "./pages/member/SessionDetail";
import Sondages from "./pages/member/Sondages";
import Feedback from "./pages/member/Feedback";
import ProposerTheme from "./pages/member/ProposerTheme";
import Ressources from "./pages/member/Ressources";
import Profil from "./pages/member/Profil";
import MemberQuestionnaires from "./pages/member/Questionnaires";
import AdminDashboard from "./pages/admin/Dashboard";
import AdminSessions from "./pages/admin/Sessions";
import AdminSessionDetail from "./pages/admin/SessionDetail";
import CreateSession from "./pages/admin/CreateSession";
import AdminSondages from "./pages/admin/Sondages";
import SondageDetail from "./pages/admin/SondageDetail";
import CreateSondage from "./pages/admin/CreateSondage";
import Themes from "./pages/admin/Themes";
import AdminRessources from "./pages/admin/Ressources";
import PastResources from "./pages/admin/PastResources";
import AddResource from "./pages/admin/AddResource";
import Membres from "./pages/admin/Membres";
import MemberDetail from "./pages/admin/MemberDetail";
import Feedbacks from "./pages/admin/Feedbacks";
import Valeurs from "./pages/member/Valeurs";
import Reglement from "./pages/member/Reglement";
import MembresPage from "./pages/member/Membres";
import MemberFormats from "./pages/member/Formats";
import AdminFormats from "./pages/admin/Formats";
import QuestionnaireDetail from "./pages/member/QuestionnaireDetail";
import UnansweredQuestionnairesModal from "./components/UnansweredQuestionnairesModal";
import SuspendedUserModal from "./components/SuspendedUserModal";
import Questionnaires from "./pages/admin/Questionnaires";
import QuestionnaireResponses from "./pages/admin/QuestionnaireResponses";
import MemberCommissions from "./pages/member/Commissions";
import MemberCommissionDetail from "./pages/member/CommissionDetail";
import Bibliotheque from "./pages/member/Bibliotheque";
import BibliothequeBookDetail from "./pages/member/BibliothequeBookDetail";
import BibliothequeLoanDetail from "./pages/member/BibliothequeLoanDetail";
import Awards from "./pages/member/Awards";
import AdminAwards from "./pages/admin/Awards";
import AwardCeremonyPreparation from "./pages/admin/AwardCeremonyPreparation";
import AwardCeremonyMode from "./pages/admin/AwardCeremonyMode";

// Dev pages (EM-010): local dev, and the online dev when VITE_SHOW_DEV_PAGES=true (Preview
// only, never Production). Lazy and behind a constant, so a production build leaves them out.
const SHOW_DEV_PAGES = import.meta.env.DEV || import.meta.env.VITE_SHOW_DEV_PAGES === "true";
const ComposantsDemo = SHOW_DEV_PAGES ? lazy(() => import("./pages/dev/ComposantsDemo")) : null;

function App() {
  return (
    <Router>
      <UnansweredQuestionnairesModal />
      <SuspendedUserModal />
      <Routes>
        {/* Auth Routes */}
        <Route path="/auth/login" element={<Login />} />
        <Route path="/auth/verify-otp" element={<VerifyOTP />} />
        <Route path="/invitation/:code" element={<InvitationPage />} />
        {/* EM-023: a guest's opinion, during the week after their session */}
        <Route path="/avis/:sessionId" element={<GuestRating />} />
        {/* EM-017: the attendance QR of the room */}
        <Route path="/presence" element={<Presence />} />

        {/* Redirect /themes to /proposer-theme */}
        <Route
          path="/themes"
          element={
            <ProtectedRoute requiredRole="member">
              <BlockGuestRoute>
                <Navigate to="/proposer-theme" replace />
              </BlockGuestRoute>
            </ProtectedRoute>
          }
        />

        {/* Member Routes */}
        <Route
          path="/"
          element={
            <ProtectedRoute requiredRole="member">
              <MemberLayout />
            </ProtectedRoute>
          }
        >
          <Route
            index
            element={
              <BlockGuestRoute>
                <Dashboard />
              </BlockGuestRoute>
            }
          />
          <Route path="sessions" element={<Sessions />} />
          <Route path="sessions/:id" element={<SessionDetail />} />
          <Route
            path="sondages"
            element={
              <BlockGuestRoute>
                <Sondages />
              </BlockGuestRoute>
            }
          />
          <Route
            path="questionnaires"
            element={
              <BlockGuestRoute>
                <MemberQuestionnaires />
              </BlockGuestRoute>
            }
          />
          <Route
            path="feedback"
            element={
              <BlockGuestRoute>
                <Feedback />
              </BlockGuestRoute>
            }
          />
          <Route
            path="proposer-theme"
            element={
              <BlockGuestRoute>
                <ProposerTheme />
              </BlockGuestRoute>
            }
          />
          <Route path="ressources" element={<Ressources />} />
          <Route path="profil" element={<Profil />} />
          <Route path="formats" element={<MemberFormats />} />
          {/* Association routes */}
          <Route path="association/valeurs" element={<Valeurs />} />
          <Route path="association/reglement" element={<Reglement />} />
          <Route path="association/membres" element={<MembresPage />} />
          <Route path="association/commissions" element={<MemberCommissions />} />
          <Route path="association/commissions/:id" element={<MemberCommissionDetail />} />
          <Route
            path="association/bibliotheque"
            element={
              <BlockGuestRoute>
                <Bibliotheque />
              </BlockGuestRoute>
            }
          />
          <Route
            path="association/bibliotheque/books/:id"
            element={
              <BlockGuestRoute>
                <BibliothequeBookDetail />
              </BlockGuestRoute>
            }
          />
          <Route
            path="association/bibliotheque/loans/:id"
            element={
              <BlockGuestRoute>
                <BibliothequeLoanDetail />
              </BlockGuestRoute>
            }
          />
          <Route
            path="questionnaires/:id"
            element={
              <BlockGuestRoute>
                <QuestionnaireDetail />
              </BlockGuestRoute>
            }
          />
          <Route
            path="awards"
            element={
              <BlockGuestRoute>
                <Awards />
              </BlockGuestRoute>
            }
          />
          {/* Old temporary route from the original Awards rollout - curation now lives in /admin/awards */}
          <Route path="awards/curation" element={<Navigate to="/admin/awards" replace />} />
        </Route>

        {/* Admin Routes */}
        <Route
          path="/admin"
          element={
            <ProtectedRoute requiredRole="admin">
              <AdminLayout />
            </ProtectedRoute>
          }
        >
          <Route index element={<AdminDashboard />} />
          <Route path="sessions" element={<AdminSessions />} />
          <Route path="sessions/create" element={<CreateSession />} />
          <Route path="sessions/:id" element={<AdminSessionDetail />} />
          <Route path="sondages" element={<AdminSondages />} />
          <Route path="sondages/create" element={<CreateSondage />} />
          <Route path="sondages/:id" element={<SondageDetail />} />
          <Route path="themes" element={<Themes />} />
          <Route path="ressources" element={<AdminRessources />} />
          <Route path="ressources/past" element={<PastResources />} />
          <Route path="ressources/add" element={<AddResource />} />
          <Route path="membres" element={<Membres />} />
          <Route path="membres/:id" element={<MemberDetail />} />
          <Route path="feedbacks" element={<Feedbacks />} />
          {/* Activités routes */}
          <Route path="activites/formats" element={<AdminFormats />} />
          <Route path="questionnaires" element={<Questionnaires />} />
          <Route path="questionnaires/:id/responses" element={<QuestionnaireResponses />} />
        </Route>

        {/* Awards organization routes: admins AND non-admin members of a commission holding the
            manage_awards capability (GET /awards/am-i-award-manager) can reach these (and only
            these) admin-space pages - see ProtectedRoute's allowAwardManager. */}
        <Route
          path="/admin"
          element={
            <ProtectedRoute requiredRole="admin" allowAwardManager>
              <AdminLayout />
            </ProtectedRoute>
          }
        >
          <Route path="awards" element={<AdminAwards />} />
          <Route path="awards/ceremonie/preparation" element={<AwardCeremonyPreparation />} />
        </Route>

        {/* Fullscreen ceremony mode - outside AdminLayout, projected during the session */}
        <Route
          path="/admin/awards/ceremonie"
          element={
            <ProtectedRoute requiredRole="admin" allowAwardManager>
              <AwardCeremonyMode />
            </ProtectedRoute>
          }
        />

        {/* 404 Route */}
        {ComposantsDemo && (
          <Route
            path="/dev/composants"
            element={
              <Suspense fallback={null}>
                <ComposantsDemo />
              </Suspense>
            }
          />
        )}

        <Route path="*" element={<NotFound />} />
      </Routes>
    </Router>
  );
}

export default App;
