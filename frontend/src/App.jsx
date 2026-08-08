import { Route, Routes } from "react-router-dom";
import Layout from "./components/Layout";
import Brand from "./pages/Brand";
import Generate from "./pages/Generate";
import Search from "./pages/Search";
import Swipe from "./pages/Swipe";

export default function App() {
  return (
    <Routes>
      <Route element={<Layout />}>
        <Route index element={<Search />} />
        <Route path="swipe" element={<Swipe />} />
        <Route path="brand" element={<Brand />} />
        <Route path="generate" element={<Generate />} />
        <Route
          path="*"
          element={
            <div className="card p-8 text-center">
              <p className="font-display text-xl">Nothing here.</p>
            </div>
          }
        />
      </Route>
    </Routes>
  );
}
