#include <cassert>
import std;
import diamond.lib_a;
import diamond.lib_b;

int main() {
    assert(std::string_view(diamond::lib_a::ssl_backend()) == "openssl");
    assert(std::string_view(diamond::lib_b::ssl_backend()) == "openssl");
    assert(!diamond::lib_a::icu_enabled());
    assert(!diamond::lib_b::icu_enabled());

    std::println("diamond-app-decisions OK: ssl={} icu={}",
                 diamond::lib_a::ssl_backend(), diamond::lib_a::icu_enabled());
    return 0;
}
