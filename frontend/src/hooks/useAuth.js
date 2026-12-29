import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { api } from '../api/http';
import { authStore } from '../api/authStore';

export const clesAuth = {
  tout: ['auth'],
  moi: () => ['auth', 'moi'],
};

export function useConnexion() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: ({ email, motDePasse }) =>
      api.publicPost('/auth/connexion/', {
        email,
        mot_de_passe: motDePasse,
      }),

    onSuccess: (donnees) => {
      authStore.setSession(donnees.acces, donnees.utilisateur);
      authStore.setRefresh(donnees.rafraichissement);

      queryClient.removeQueries();
      queryClient.setQueryData(clesAuth.moi(), donnees.utilisateur);
    },
  });
}

export function useMoi() {
  return useQuery({
    queryKey: clesAuth.moi(),
    queryFn: () => api.get('/auth/moi/'),
    enabled: authStore.aUnRefresh() || Boolean(authStore.getAcces()),
    staleTime: Infinity,
  });
}

export function useModifierProfil() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (corps) => api.patch('/auth/moi/', corps),

    onSuccess: (data) => {
      queryClient.setQueryData(clesAuth.moi(), data);
    },
  });
}

export function useChangerMotDePasse() {
  return useMutation({
    mutationFn: (donnees) =>
      api.post('/auth/mot-de-passe/', donnees),
  });
}

export function useDeconnexion() {
  const queryClient = useQueryClient();

  return () => {
    authStore.clear();
    queryClient.clear();
  };
}