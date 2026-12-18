declare module "plotly.js-cartesian-dist-min" {
  const api: {
    react: (
      el: HTMLElement,
      data: object[],
      layout: object,
      config: object,
    ) => Promise<void>;
    relayout: (el: HTMLElement, settings: object) => Promise<void>;
    purge: (el: HTMLElement) => void;
  };
  export default api;
}
