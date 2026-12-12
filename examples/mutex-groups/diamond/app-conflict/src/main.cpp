import std;
import diamond.lib_a;
import diamond.lib_b;

int main() {
    std::println("{} {}", diamond::lib_a::ssl_backend(), diamond::lib_b::ssl_backend());
    return 0;
}
