// « Modifier » on a resource card (EM-021): only for a member whose commission holds the
// capability of the resource's kind; the API checks it again (PATCH /resources/{id}).
// Title, description and, except for an uploaded file, the link.
import { useState } from "react";
import { Button, Modal, TextArea, TextField } from "../common";
import { useUpdateResource } from "../../services/hooks/useResources";
import { ResourceKind, ResourcePublicationRights, UpdateResourceRequest } from "../../types/resource";
import { canEditResource } from "../../utils/resourceUtils";

export interface EditableResource {
  id: string;
  kind?: ResourceKind;
  resourceType?: string;
  title: string;
  description?: string | null;
  link?: string | null;
}

interface EditResourceButtonProps {
  resource: EditableResource;
  rights?: ResourcePublicationRights;
}

const EditResourceButton = ({ resource, rights }: EditResourceButtonProps) => {
  const update = useUpdateResource();
  const [open, setOpen] = useState(false);
  const [title, setTitle] = useState(resource.title);
  const [description, setDescription] = useState(resource.description ?? "");
  const [link, setLink] = useState(resource.link ?? "");
  const [errors, setErrors] = useState<Record<string, string>>({});
  if (!canEditResource(resource.kind, rights)) return null;

  const editsLink = resource.resourceType !== "file";

  const openModal = () => {
    setTitle(resource.title);
    setDescription(resource.description ?? "");
    setLink(resource.link ?? "");
    setErrors({});
    setOpen(true);
  };

  const submit = (event: React.FormEvent) => {
    event.preventDefault();
    const found: Record<string, string> = {};
    if (!title.trim()) found.title = "Le titre est obligatoire";
    if (!description.trim()) found.description = "La description est obligatoire";
    if (editsLink && !link.trim()) found.link = "Le lien est obligatoire";
    setErrors(found);
    if (Object.keys(found).length > 0) return;

    const data: UpdateResourceRequest = { title: title.trim(), description: description.trim() };
    if (editsLink) data.link = link.trim();
    update.mutate({ id: resource.id, data }, { onSuccess: () => setOpen(false) });
  };

  return (
    <>
      <button
        type="button"
        onClick={openModal}
        className="w-full mt-2 py-2 text-sm text-gray-600 border border-gray-200 rounded-lg hover:bg-gray-50"
      >
        <i className="fa-solid fa-pen mr-2"></i>
        Modifier
      </button>
      <Modal
        open={open}
        onClose={() => setOpen(false)}
        dismissible={!update.isPending}
        title="Modifier la ressource"
        footer={
          <>
            <Button variant="secondary" onClick={() => setOpen(false)} disabled={update.isPending}>
              Annuler
            </Button>
            <Button type="submit" form={`edit-resource-${resource.id}`} loading={update.isPending}>
              Enregistrer
            </Button>
          </>
        }
      >
        <form id={`edit-resource-${resource.id}`} onSubmit={submit} className="space-y-4">
          <TextField
            label="Titre"
            required
            value={title}
            onChange={(e) => setTitle(e.target.value)}
            error={errors.title}
          />
          <TextArea
            label="Description"
            required
            rows={4}
            value={description}
            onChange={(e) => setDescription(e.target.value)}
            error={errors.description}
          />
          {editsLink && (
            <TextField
              label="Lien"
              required
              type="url"
              value={link}
              onChange={(e) => setLink(e.target.value)}
              error={errors.link}
            />
          )}
        </form>
      </Modal>
    </>
  );
};

export default EditResourceButton;
