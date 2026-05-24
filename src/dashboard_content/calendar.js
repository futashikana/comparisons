const fs = require('fs');
const readline = require('readline');
const { stdin: input, stdout: output } = require('process');

const FILE_NAME = "tasks.json";

// ------------------ FILE HANDLING ------------------ //
function loadTasks() {
    if (fs.existsSync(FILE_NAME)) {
        const data = fs.readFileSync(FILE_NAME, 'utf8');
        return JSON.parse(data);
    }
    return {};
}

function saveTasks(tasks) {
    fs.writeFileSync(FILE_NAME, JSON.stringify(tasks, null, 4), 'utf8');
}

// ------------------ DISPLAY ------------------ //
function displayCalendar(year, month, tasks) {
    if (month < 1 || month > 12) {
        console.log("Invalid month.");
        return;
    }

    const monthNames = [
        "", "January", "February", "March", "April", "May", "June",
        "July", "August", "September", "October", "November", "December"
    ];

    console.log(`\n--- ${monthNames[month]} ${year} ---`);
    printMonthCalendar(year, month);

    console.log("Scheduled Tasks:");
    let found = false;

    for (const date in tasks) {
        const d = new Date(date);
        if (isNaN(d)) continue;

        if (d.getFullYear() === year && (d.getMonth() + 1) === month) {
            for (const task of tasks[date]) {
                const due = task.due ? `(Due: ${task.due})` : "(No due time)";
                console.log(`${date} - ${task.desc} ${due}`);
                found = true;
            }
        }
    }

    if (!found) {
        console.log("No tasks this month.");
    }
}

// Helper function to print a text calendar similar to Python's calendar.TextCalendar().formatmonth
function printMonthCalendar(year, month) {
    const daysOfWeek = ['Su', 'Mo', 'Tu', 'We', 'Th', 'Fr', 'Sa'];
    console.log(daysOfWeek.join(' '));

    const firstDay = new Date(year, month - 1, 1);
    const lastDay = new Date(year, month, 0);
    const startDay = firstDay.getDay();
    const totalDays = lastDay.getDate();

    let calendarStr = '';
    // Add initial spaces
    for (let i = 0; i < startDay; i++) {
        calendarStr += '   ';
    }

    for (let day = 1; day <= totalDays; day++) {
        calendarStr += day.toString().padStart(2, ' ') + ' ';
        if ((startDay + day) % 7 === 0) {
            calendarStr += '\n';
        }
    }
    console.log(calendarStr.trim());
}

// ------------------ ADD TASK ------------------ //
async function addTask(tasks, rl) {
    const date = (await questionAsync(rl, "Enter date (YYYY-MM-DD): ")).trim();

    if (!isValidDate(date)) {
        console.log("Invalid date format.");
        return;
    }

    const desc = (await questionAsync(rl, "Task description: ")).trim();
    const due = (await questionAsync(rl, "Due time (optional): ")).trim();

    if (!tasks[date]) {
        tasks[date] = [];
    }

    tasks[date].push({
        desc: desc,
        due: due ? due : null
    });

    saveTasks(tasks);
    console.log("Task saved!");
}

// Helper to validate date string YYYY-MM-DD
function isValidDate(dateString) {
    const regex = /^\d{4}-\d{2}-\d{2}$/;
    if (!regex.test(dateString)) return false;
    const d = new Date(dateString);
    if (isNaN(d.getTime())) return false;
    // Check if date parts match (to avoid JS auto-correction)
    const [year, month, day] = dateString.split('-').map(Number);
    return d.getFullYear() === year && (d.getMonth() + 1) === month && d.getDate() === day;
}

// Helper to wrap readline question into a Promise
function questionAsync(rl, query) {
    return new Promise(resolve => rl.question(query, resolve));
}

// ------------------ MAIN LOOP ------------------ //
async function main() {
    const tasks = loadTasks();
    const rl = readline.createInterface({ input, output });

    while (true) {
        console.log("\n==== TASK CALENDAR ====");
        console.log("1. View Calendar");
        console.log("2. Add Task");
        console.log("3. Exit");

        const choice = (await questionAsync(rl, "Choose: ")).trim();

        if (choice === "1") {
            try {
                const yearStr = await questionAsync(rl, "Year: ");
                const monthStr = await questionAsync(rl, "Month (1-12): ");
                const year = parseInt(yearStr, 10);
                const month = parseInt(monthStr, 10);
                if (isNaN(year) || isNaN(month)) {
                    console.log("Invalid number.");
                } else {
                    displayCalendar(year, month, tasks);
                }
            } catch {
                console.log("Invalid number.");
            }
        } else if (choice === "2") {
            await addTask(tasks, rl);
        } else if (choice === "3") {
            console.log("Goodbye.");
            rl.close();
            break;
        } else {
            console.log("Invalid option.");
        }
    }
}

// ------------------ RUN ------------------ //
if (require.main === module) {
    main();
}