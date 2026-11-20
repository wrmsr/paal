.text
.balign 16
.globl spill_lifetimes
spill_lifetimes:
	sd fp, -16(sp)
	sd ra, -8(sp)
	add fp, sp, -16
	add sp, sp, -176
	sd s1, 0(sp)
	sd s2, 8(sp)
	sd s3, 16(sp)
	sd s4, 24(sp)
	sd s5, 32(sp)
	sd s6, 40(sp)
	sd s7, 48(sp)
	sd s8, 56(sp)
	sd s9, 64(sp)
	sd s10, 72(sp)
	sd s11, 80(sp)
	sw a1, -28(fp)
	mv s1, a0
	li s4, 0
	li s3, 0
.L1:
	li a1, 0
	mv a0, s1
	call makel
	sd a0, -24(fp)
	li a0, 0
	call makew
	sw a0, -32(fp)
	li a1, 1
	mv a0, s1
	call makel
	sd a0, -40(fp)
	li a0, 1
	call makew
	sw a0, -52(fp)
	li a1, 2
	mv a0, s1
	call makel
	sd a0, -48(fp)
	li a0, 2
	call makew
	sw a0, -56(fp)
	li a1, 3
	mv a0, s1
	call makel
	sd a0, -64(fp)
	li a0, 3
	call makew
	mv s2, a0
	li a1, 4
	mv a0, s1
	call makel
	mv s5, a0
	li a0, 4
	call makew
	mv s6, a0
	li a1, 5
	mv a0, s1
	call makel
	mv s7, a0
	li a0, 5
	call makew
	mv s8, a0
	li a1, 6
	mv a0, s1
	call makel
	mv s9, a0
	li a0, 6
	call makew
	mv s10, a0
	li a1, 7
	mv a0, s1
	call makel
	mv s11, a0
	li a0, 7
	call makew
	mv t1, a0
	ld a6, -64(fp)
	lw a5, -56(fp)
	ld a4, -48(fp)
	lw a3, -52(fp)
	ld a2, -40(fp)
	lw a1, -32(fp)
	ld a0, -24(fp)
	li t0, 64
	sub sp, sp, t0
	mv t0, sp
	add t2, t0, 56
	sext.w t1, t1
	sd t1, 0(t2)
	add t1, t0, 48
	sd s11, 0(t1)
	add t2, t0, 40
	sext.w t1, s10
	sd t1, 0(t2)
	add t1, t0, 32
	sd s9, 0(t1)
	add t2, t0, 24
	sext.w t1, s8
	sd t1, 0(t2)
	add t1, t0, 16
	sd s7, 0(t1)
	add t2, t0, 8
	sext.w t1, s6
	sd t1, 0(t2)
	add t0, t0, 0
	sd s5, 0(t0)
	mv a7, s2
	call consume
	sd a0, -16(fp)
	li t0, -64
	sub sp, sp, t0
	li a1, 8
	mv a0, s1
	call makel
	sd a0, -24(fp)
	li a0, 8
	call makew
	sw a0, -32(fp)
	li a1, 9
	mv a0, s1
	call makel
	sd a0, -40(fp)
	li a0, 9
	call makew
	sw a0, -52(fp)
	li a1, 10
	mv a0, s1
	call makel
	sd a0, -48(fp)
	li a0, 10
	call makew
	sw a0, -56(fp)
	li a1, 11
	mv a0, s1
	call makel
	sd a0, -64(fp)
	li a0, 11
	call makew
	mv s6, a0
	li a1, 12
	mv a0, s1
	call makel
	mv s7, a0
	li a0, 12
	call makew
	mv s8, a0
	li a1, 13
	mv a0, s1
	call makel
	mv s9, a0
	li a0, 13
	call makew
	mv s10, a0
	li a1, 14
	mv a0, s1
	call makel
	mv s11, a0
	li a0, 14
	call makew
	mv s2, a0
	li a1, 15
	mv a0, s1
	call makel
	mv s5, a0
	li a0, 15
	call makew
	mv t2, s5
	mv t1, s2
	mv t3, a0
	ld a6, -64(fp)
	lw a5, -56(fp)
	ld a4, -48(fp)
	lw a3, -52(fp)
	ld a2, -40(fp)
	lw a1, -32(fp)
	ld a0, -24(fp)
	ld s5, -16(fp)
	lw s2, -28(fp)
	li t0, 64
	sub sp, sp, t0
	mv t0, sp
	add t4, t0, 56
	sext.w t3, t3
	sd t3, 0(t4)
	add t3, t0, 48
	sd t2, 0(t3)
	add t2, t0, 40
	sext.w t1, t1
	sd t1, 0(t2)
	add t1, t0, 32
	sd s11, 0(t1)
	add t2, t0, 24
	sext.w t1, s10
	sd t1, 0(t2)
	add t1, t0, 16
	sd s9, 0(t1)
	add t2, t0, 8
	sext.w t1, s8
	sd t1, 0(t2)
	add t0, t0, 0
	sd s7, 0(t0)
	mv a7, s6
	call consume
	mv t0, a0
	li t1, -64
	sub sp, sp, t1
	add t0, s5, t0
	add s5, s4, t0
	addw s3, s3, 1
	sltu t1, s3, s2
	beqz t1, .L3
	mv s4, s5
	j .L1
.L3:
	add a0, s4, t0
	ld s1, 0(sp)
	ld s2, 8(sp)
	ld s3, 16(sp)
	ld s4, 24(sp)
	ld s5, 32(sp)
	ld s6, 40(sp)
	ld s7, 48(sp)
	ld s8, 56(sp)
	ld s9, 64(sp)
	ld s10, 72(sp)
	ld s11, 80(sp)
	add sp, fp, 16
	ld ra, 8(fp)
	ld fp, 0(fp)
	ret
.type spill_lifetimes, @function
.size spill_lifetimes, .-spill_lifetimes
/* end function spill_lifetimes */

.section .note.GNU-stack,"",@progbits
