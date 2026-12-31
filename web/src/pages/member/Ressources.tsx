import { useState } from "react";
import NextSessionResources from "../../components/member/NextSessionResources";
import PastSessionResources from "../../components/member/PastSessionResources";
import PublishResourceModal from "../../components/member/PublishResourceModal";
import { useResourcePublicationRights } from "../../services/hooks/useResources";

// Resources of the sessions (EM-021): read by everyone, published only by the members of a
// commission that holds the capability (the button shows only for them).
const Ressources = () => {
  const [showModal, setShowModal] = useState(false);
  const { data: rights } = useResourcePublicationRights();
  const canPublish = Boolean(rights?.canPublishResources || rights?.canPublishMinutes);

  return (
    <div>
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between mb-6 gap-4 sm:gap-0">
        <h1 className="text-2xl font-bold text-gray-900">Ressources</h1>
        {canPublish && (
          <button
            onClick={() => setShowModal(true)}
            className="px-6 py-2.5 bg-gradient-to-r from-primary to-red-500 text-white font-semibold rounded-xl hover:shadow-lg hover:shadow-primary/30 transition-all flex items-center justify-center sm:justify-start"
          >
            <i className="fa-solid fa-plus mr-2"></i>
            Publier une ressource
          </button>
        )}
      </div>
      <NextSessionResources rights={rights} />
      <PastSessionResources rights={rights} />
      {rights && canPublish && (
        <PublishResourceModal isOpen={showModal} onClose={() => setShowModal(false)} rights={rights} />
      )}
    </div>
  );
};

export default Ressources;
