import { defineStore } from "pinia";
import { ref, computed } from "vue";
import {
  workroomApi,
  type Workroom,
  type AvailableWorkroom,
} from "@/api/workroom";

// Which workroom bots this account is linked to (or could link to). Drives
// whether the "Проекты" entry is shown at all. A failed fetch (old backend,
// no permission) just hides the entry.
export const useWorkroomStore = defineStore("workroom", () => {
  const workrooms = ref<Workroom[]>([]);
  const available = ref<AvailableWorkroom[]>([]);
  const loaded = ref(false);

  const hasAny = computed(
    () => workrooms.value.length > 0 || available.value.length > 0,
  );

  // Bots the account can still link to (not linked yet).
  const linkable = computed(() =>
    available.value.filter(
      (a) => !workrooms.value.some((w) => w.bot_id === a.bot_id),
    ),
  );

  async function load() {
    try {
      const data = await workroomApi.getMy();
      workrooms.value = data.workrooms || [];
      available.value = data.available || [];
    } catch {
      workrooms.value = [];
      available.value = [];
    } finally {
      loaded.value = true;
    }
  }

  async function ensureLoaded() {
    if (!loaded.value) await load();
  }

  function reset() {
    workrooms.value = [];
    available.value = [];
    loaded.value = false;
  }

  return { workrooms, available, loaded, hasAny, linkable, load, ensureLoaded, reset };
});
