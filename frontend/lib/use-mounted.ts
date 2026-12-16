import { useEffect, useRef } from "react";

/** Tells whether the component is still on the page, for work that ends later. */
export function useMounted() {
  const mounted = useRef(false);
  useEffect(() => {
    mounted.current = true;
    return () => {
      mounted.current = false;
    };
  }, []);
  return mounted;
}
