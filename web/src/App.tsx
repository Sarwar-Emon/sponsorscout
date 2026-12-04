// All the pages and their addresses.
import { BrowserRouter, Route, Routes } from "react-router-dom";
import Layout from "./components/Layout";
import { Empty } from "./components/Status";
import About from "./pages/About";
import Ask from "./pages/Ask";
import Companies from "./pages/Companies";
import Company from "./pages/Company";
import Home from "./pages/Home";
import Jobs from "./pages/Jobs";
import NoLottery from "./pages/NoLottery";
import Offer from "./pages/Offer";

export default function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route element={<Layout />}>
          <Route index element={<Home />} />
          <Route path="companies" element={<Companies />} />
          <Route path="companies/:id" element={<Company />} />
          <Route path="jobs" element={<Jobs />} />
          <Route path="offer" element={<Offer />} />
          <Route path="no-lottery" element={<NoLottery />} />
          <Route path="ask" element={<Ask />} />
          <Route path="about" element={<About />} />
          <Route path="*" element={<Empty title="Page not found" />} />
        </Route>
      </Routes>
    </BrowserRouter>
  );
}
