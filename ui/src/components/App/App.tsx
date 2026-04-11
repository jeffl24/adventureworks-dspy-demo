import { useEffect, useState } from "react";
import { Routes, Route, useLocation, Navigate } from "react-router-dom";
import Header from "../Header/Header";
import { Box, CssBaseline, ThemeProvider, Toolbar } from "@mui/material";
import Footer from "../Footer/Footer";
import ChatContainer from "../ChatContainer";
import { useDispatch } from "react-redux";
import { fetchTokenData } from "../../redux/thunks/tokenThunks";
import { AppDispatch, RootState } from "../../store";
import SideBar from "../SideBar/SideBar";
import useSidebar from "../../hooks/useSidebar";
import darkTheme from "../../styles/darkTheme";
import lightTheme from "../../styles/lightTheme";
import { Main } from "./App.styles";
import { useSelector } from "react-redux";
import FactSystemLayout from "../FactSystem/FactSystemLayout";
import ReportsLayout from "../Reports/ReportsLayout";
import { generateUUID } from "../../utils/uuidUtils";

function App() {
  const [loggedIn, setLoggedIn] = useState(false);
  const { darkMode } = useSelector((state: RootState) => state.localSettings);
  const location = useLocation();
  const dispatch: AppDispatch = useDispatch();
  const {
    sidebarOpen,
    chatMap,
    updateSidebar,
    handleLoadSession,
    handleSidebarToggle,
    handleNewSession,
    handleDeleteSession,
  } = useSidebar();

  const isFactsPage = location.pathname === '/facts';
  const isReportsPage = location.pathname === '/reports';

  // Local-only: the API accepts requests without an Authorization header,
  // so there's nothing to check — flip logged-in immediately.
  useEffect(() => {
    setLoggedIn(true);
  }, []);

  // Initialize the application after logged in
  useEffect(() => {
    if (loggedIn) {
      updateSidebar();
      dispatch(fetchTokenData());
    }
  }, [loggedIn, dispatch]);

  return (
    <ThemeProvider theme={darkMode ? darkTheme : lightTheme}>
      {/* Set consistent css style(s) */}
      <CssBaseline />
      
      <Box
        sx={{
          display: "flex",
          flexDirection: "column",
          height: "100vh",
          overflow: (isFactsPage || isReportsPage) ? "auto" : "hidden", // required for scrolling to work on reports pages
        }}
      >
        {/* Fixed Header */}
        <Header
          open={sidebarOpen}
          onToggleSidebar={handleSidebarToggle}
          onNewSession={handleNewSession}
        />

        {/* Toolbar Spacer */}
        <Toolbar />

        {/* SideBar */}
        <SideBar
          open={sidebarOpen}
          userSessions={chatMap}
          onToggleSidebar={handleSidebarToggle}
          onLoadSession={handleLoadSession}
          onNewSession={handleNewSession}
          onDeleteSession={handleDeleteSession}
        />

        {/* Main Content Area */}
        <Main open={!(isFactsPage || isReportsPage) && sidebarOpen}>
          {loggedIn && (
            <Routes>
              <Route path="/" element={<Navigate to={`/chat/${generateUUID()}`} replace />} />
              <Route path="/chat" element={<Navigate to={`/chat/${generateUUID()}`} replace />} />
              <Route path="/chat/:sessionId" element={<ChatContainer />} />
              <Route path="/facts" element={<FactSystemLayout />} />
              <Route path="/reports" element={<ReportsLayout />} />
            </Routes>
          )}
        </Main>

        {/* Fixed Footer - Hide on facts or reports pages */}
        {!(isFactsPage || isReportsPage) && <Footer open={sidebarOpen} />}
      </Box>
    </ThemeProvider>
  );
}

export default App;
