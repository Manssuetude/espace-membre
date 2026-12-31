// EM-026: suspending, reactivating and deleting a member are done in the Espace Bureau
// (EB-022). This header only shows the member.
import { useNavigate } from "react-router-dom";
import { Member } from "../../types/member";

interface MemberHeaderProps {
  member: Member;
}

const MemberHeader = ({ member }: MemberHeaderProps) => {
  const navigate = useNavigate();

  return (
    <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4 mb-6 sm:mb-8">
      <div className="flex items-center gap-4">
        <button onClick={() => navigate(-1)} className="text-gray-500 hover:text-gray-700 transition-colors">
          <i className="fa-solid fa-arrow-left text-xl"></i>
        </button>
        <div>
          <h1 className="text-2xl sm:text-3xl font-bold text-gray-900">{member.name}</h1>
          <p className="text-gray-500 mt-1">{member.email}</p>
        </div>
      </div>
    </div>
  );
};

export default MemberHeader;
