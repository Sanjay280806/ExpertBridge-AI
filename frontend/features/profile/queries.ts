import { useMutation, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";

import { api } from "@/lib/api";
import type { Me, ProfileChanges } from "@/types/api";

/**
 * The answer is the new profile. It replaces the signed-in user at once, so the new name or picture
 * shows everywhere. Pages with other people's names are read again.
 */
function useShowProfile() {
  const queryClient = useQueryClient();
  return (me: Me) => {
    queryClient.setQueryData(["me"], me);
    void queryClient.invalidateQueries({ queryKey: ["tickets"] });
    void queryClient.invalidateQueries({ queryKey: ["dashboard"] });
  };
}

export function useUpdateProfile() {
  const show = useShowProfile();
  return useMutation({
    mutationFn: (changes: ProfileChanges) =>
      api<Me>("/users/me", { method: "PATCH", body: changes }),
    // The form shows problems next to the field.
    meta: { showsOwnError: true },
    onSuccess: (me) => {
      show(me);
      toast.success("Profile saved");
    },
  });
}

export function useUploadAvatar() {
  const show = useShowProfile();
  return useMutation({
    mutationFn: (file: File) => {
      const body = new FormData();
      body.append("file", file);
      return api<Me>("/users/me/avatar", { method: "PUT", body });
    },
    onSuccess: (me) => {
      show(me);
      toast.success("Picture saved");
    },
  });
}

export function useRemoveAvatar() {
  const show = useShowProfile();
  return useMutation({
    mutationFn: () => api<Me>("/users/me/avatar", { method: "DELETE" }),
    onSuccess: (me) => {
      show(me);
      toast.success("Picture removed");
    },
  });
}
