import java.io.*;
import java.util.concurrent.*;

/**
 * Arbitre.java - Arbitre Java pour le jeu Awale M1 AI Variant
 * 
 * PROTOCOLE DE COMMUNICATION:
 * - L'arbitre lance 2 processus persistants (un par joueur)
 * - L'arbitre envoie "START" au premier joueur
 * - Chaque joueur recoit le coup adverse et repond avec son coup
 * - Format des coups: NC ou N=trou(1-16), C=couleur(R|B|TR|TB)
 * - Fin: le joueur envoie "RESULT dernier_coup scoreJ1 scoreJ2"
 * - Limite: "RESULT LIMIT scoreJ1 scoreJ2" si 400 coups atteints
 * 
 * Usage:
 *   javac Arbitre.java
 *   java Arbitre
 * 
 * IMPORTANT: Utiliser -u avec Python pour desactiver le buffering!
 */
public class Arbitre {

    private static final int TIMEOUT_SECONDS = 3;

    public static void main(String[] args) throws Exception {
        // Lancement des deux joueurs
        Process processA = startProcess("python -u player.py");
        Process processB = startProcess("python -u player.py");

        Joueur joueurA = new Joueur("A", processA);  // Player 1 (trous impairs)
        Joueur joueurB = new Joueur("B", processB);  // Player 2 (trous pairs)

        Joueur courant = joueurA;
        Joueur autre = joueurB;

        String coup = "START";
        int nbCoups = 0;

        while (true) {
            // Envoi du coup a jouer (ou START au debut)
            courant.receive(coup);

            // Attente de la reponse avec timeout
            coup = courant.response(TIMEOUT_SECONDS);

            if (coup == null) {
                disqualifier(courant, "timeout");
                break;
            }

            coup = coup.trim();
            nbCoups++;

            System.out.println(courant.nom + " -> " + coup);

            // Fin de partie detectee par un joueur
            if (coup.startsWith("RESULT")) {
                break;
            }

            // Verification limite 400 coups (au cas ou le joueur n'a pas detecte)
            if (nbCoups >= 400) {
                System.out.println("RESULT LIMIT - 400 coups atteints");
                break;
            }

            // Validation basique du format
            if (!coupValide(coup)) {
                disqualifier(courant, "coup invalide: " + coup);
                break;
            }

            // Changement de joueur
            Joueur tmp = courant;
            courant = autre;
            autre = tmp;
        }

        joueurA.destroy();
        joueurB.destroy();
        System.out.println("Fin.");
    }

    private static Process startProcess(String command) throws IOException {
        ProcessBuilder pb = new ProcessBuilder();
        if (System.getProperty("os.name").toLowerCase().contains("win")) {
            pb.command("cmd.exe", "/c", command);
        } else {
            pb.command("sh", "-c", command);
        }
        pb.redirectErrorStream(false);
        return pb.start();
    }

    /**
     * Validation du format d'un coup: N(R|B|TR|TB) ou N=1-16
     */
    private static boolean coupValide(String coup) {
        if (coup == null || coup.isEmpty()) return false;
        return coup.matches("^(1[0-6]|[1-9])(R|B|TR|TB)$");
    }

    private static void disqualifier(Joueur j, String raison) {
        System.out.println("RESULT TIMEOUT - Joueur " + j.nom + " disqualifie (" + raison + ")");
    }

    /**
     * Classe Joueur - Gere la communication avec un processus persistant
     */
    static class Joueur {
        String nom;
        Process process;
        BufferedWriter in;
        BufferedReader out;
        ExecutorService executor = Executors.newSingleThreadExecutor();

        Joueur(String nom, Process p) {
            this.nom = nom;
            this.process = p;
            this.in = new BufferedWriter(new OutputStreamWriter(p.getOutputStream()));
            this.out = new BufferedReader(new InputStreamReader(p.getInputStream()));
        }

        void receive(String msg) throws IOException {
            in.write(msg);
            in.newLine();
            in.flush();
        }

        String response(int timeoutSeconds) {
            Future<String> future = executor.submit(() -> out.readLine());
            try {
                return future.get(timeoutSeconds, TimeUnit.SECONDS);
            } catch (TimeoutException e) {
                future.cancel(true);
                return null;
            } catch (Exception e) {
                return null;
            }
        }

        void destroy() {
            executor.shutdownNow();
            process.destroyForcibly();
        }
    }
}
