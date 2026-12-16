import { type Ref, ref, watch } from "vue";

export function useDebounced<T>(source: Ref<T>, delayMs = 250) {
  const debounced = ref(source.value) as Ref<T>;
  let timer: ReturnType<typeof setTimeout> | undefined;
  watch(source, (value) => {
    clearTimeout(timer);
    timer = setTimeout(() => {
      debounced.value = value;
    }, delayMs);
  });
  return debounced;
}
