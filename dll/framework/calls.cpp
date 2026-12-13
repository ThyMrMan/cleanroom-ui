// Papyrus calling into an open menu's movie (CRUI_Framework.Invoke and Set; docs/spin_offs.md#ui-calls).
//
// F4SE's own UI.Invoke and UI.Set run the movie's code on the Papyrus VM's thread and lock only the menu table. The
// UI runs the same movies at the same time (UI::AdvanceMenus), and two threads in Scaleform crash the game. Here the
// values are copied out of the VM at the call, and the movie gets them in an F4SE UI task. The game runs those in UI
// message processing (1.11.240 RVA 0x1A80610), which each of its callers finishes before advancing the menus
// (0x1A81810) on the same thread. Calls run in the order they were made.
#include "condition.h"

#include <optional>
#include <string>
#include <utility>
#include <variant>
#include <vector>

namespace crui {

namespace {

using Var = RE::BSScript::Variable;

// A Papyrus value copied out of the VM: nothing (None, a form, a struct), a number, text, a list, or a Var held in a
// list, which the movie gets as {__var__: value}, as F4SE gives it.
struct Plain {
    struct Boxed {
        std::vector<Plain> value;
    };
    std::variant<std::monostate, bool, std::int32_t, double, std::string, std::vector<Plain>, Boxed> value;
};

Plain Copy(const Var *var) {
    if (!var) return {};
    if (var->is<bool>()) return {RE::BSScript::get<bool>(*var)};
    if (var->is<std::int32_t>()) return {RE::BSScript::get<std::int32_t>(*var)};
    if (var->is<float>()) return {double(RE::BSScript::get<float>(*var))};
    if (var->is<RE::BSFixedString>()) return {std::string(RE::BSScript::get<RE::BSFixedString>(*var).c_str())};
    if (var->is<Var>()) {
        const Var *inner = RE::BSScript::get<Var>(*var);
        return inner ? Plain{Plain::Boxed{{Copy(inner)}}} : Plain{};
    }
    if (!var->is<RE::BSScript::Array>()) return {};
    std::vector<Plain> list;
    if (auto array = RE::BSScript::get<RE::BSScript::Array>(*var))
        for (const Var &element : array->elements) list.push_back(Copy(&element));
    return {std::move(list)};
}

// `plain` as a value of `movie`.
Value Flash(Movie *movie, const Plain &plain) {
    Value out;
    if (auto *flag = std::get_if<bool>(&plain.value)) out = *flag;
    else if (auto *whole = std::get_if<std::int32_t>(&plain.value)) out = *whole;
    else if (auto *number = std::get_if<double>(&plain.value)) out = *number;
    else if (auto *text = std::get_if<std::string>(&plain.value)) out = String(movie, *text);
    else if (auto *boxed = std::get_if<Plain::Boxed>(&plain.value)) {
        movie->CreateObject(&out);
        out.SetMember("__var__", Flash(movie, boxed->value.front()));
    } else if (auto *list = std::get_if<std::vector<Plain>>(&plain.value)) {
        movie->CreateArray(&out);
        for (const Plain &element : *list) out.PushBack(Flash(movie, element));
    }
    return out;
}

// Run `act` on menu `menu`'s movie on the UI thread; a menu closed by then is logged and left alone.
template <class F>
bool OnMovie(const std::string &menu, const std::string &path, F act) {
    if (!Tasks()) return false;
    Tasks()->AddUITask([menu, path, act = std::move(act)] {
        Movie *movie = MenuMovie(menu.c_str());
        if (!movie) REX::WARN("{}: {} not reached, the menu is not open", menu, path);
        else if (!act(movie)) REX::WARN("{}: {} failed", menu, path);
    });
    return true;
}

// Papyrus: call function `path` of menu `menu`'s movie with `args`.
bool InvokeNative(std::monostate, std::string menu, std::string path, std::vector<const Var *> args) {
    std::vector<Plain> plain;
    for (const Var *arg : args) plain.push_back(Copy(arg));
    return OnMovie(menu, path, [path, plain = std::move(plain)](Movie *movie) {
        std::vector<Value> values;
        for (const Plain &arg : plain) values.push_back(Flash(movie, arg));
        return movie->Invoke(path.c_str(), nullptr, values.data(), std::uint32_t(values.size()));
    });
}

// Papyrus: set variable `path` of menu `menu`'s movie to `value`.
bool SetNative(std::monostate, std::string menu, std::string path, const Var *value) {
    return OnMovie(menu, path, [path, plain = Copy(value)](Movie *movie) {
        return movie->SetVariable(path.c_str(), Flash(movie, plain));
    });
}

}  // namespace

void RegisterCalls(RE::BSScript::IVirtualMachine *vm) {
    // Callable without waiting (F4SE's NoWait flag): each only copies its values and queues a task.
    vm->BindNativeMethod("CRUI_Framework", "Invoke", InvokeNative, true);
    vm->BindNativeMethod("CRUI_Framework", "Set", SetNative, true);
}

}  // namespace crui
