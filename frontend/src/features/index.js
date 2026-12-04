// 功能擴充區（前端）。
// 新增功能：複製 features/_template 資料夾，改成自己的名稱（不要以 _ 開頭）。
// 資料夾內的 index.jsx 會被自動載入，並出現在頁面上方的分頁列。
const modules = import.meta.glob('./*/index.jsx', { eager: true });

const features = Object.entries(modules)
  .filter(([path]) => !path.startsWith('./_'))
  .map(([, mod]) => mod.default)
  .filter((f) => f && f.id && f.title && f.component);

export default features;
